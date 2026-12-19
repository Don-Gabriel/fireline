"""Fetch the whole Nilgiris district at 100 m, once, and cache it for offline use.

    python scripts/fetch_district_data.py              # terrain, land cover, OpenStreetMap
    python scripts/fetch_district_data.py --reuse-osm  # rebuild from the OpenStreetMap answer already saved
    python scripts/fetch_district_data.py --only osm   # or: --only terrain

Until now the system knew four 6.4 km sheets. This stores the same layers for the whole 79 x 72 km
district on the same 100 m grid, so that a fire can be planned anywhere in it.

Sources (all open, no account or key):
  elevation   Copernicus DEM GLO-30 (30 m), public bucket copernicus-dem-30m on AWS
  land cover  ESA WorldCover 2021 v200 (10 m), public bucket esa-worldcover on AWS
  roads, places, water   OpenStreetMap through the Overpass API. (c) OpenStreetMap contributors, ODbL

Writes
  data/real/district_100m.npz     elevation, land-cover shares, road class, water, streams
  data/real/district_places.json  named places with their grid cell
  data/raw/osm/district_osm.json  the OpenStreetMap answer as received (not in git)
  docs/DISTRICT_DATA.md           what was fetched, how big, and what the checks found
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
import requests
from pyproj import Transformer
from rasterio import features
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from shapely.geometry import LineString, Polygon, mapping
from shapely.ops import polygonize, unary_union

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline.dataquality import check_grid                                                   # noqa: E402
from fireline.realdata import COVER_CLASSES, COVER_NAMES, DATA_DIR, SITES, UTM, load_terrain  # noqa: E402
from fireline.region import REGION, load_layers                                               # noqa: E402

DEM_URL = ("https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N11_00_E076_00_DEM/"
           "Copernicus_DSM_COG_10_N11_00_E076_00_DEM.tif")
COVER_URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N09E075_Map.tif"
# Public Overpass servers, tried in turn. They ask for a named client; the name says what the tool is and nothing else.
OVERPASS = ("https://overpass.openstreetmap.fr/api/interpreter", "https://overpass-api.de/api/interpreter")
CLIENT = {"User-Agent": "wildfire-planning-research/0.1"}
CELL = 100.0
STORE = DATA_DIR / "district_100m.npz"
PLACES = DATA_DIR / "district_places.json"
RAW_OSM = ROOT / "data" / "raw" / "osm" / "district_osm.json"

# Road class stored per cell: the highest class that touches the cell.
ROAD_CLASS = {3: ("motorway", "trunk", "primary", "secondary", "motorway_link", "trunk_link", "primary_link", "secondary_link"),
              2: ("tertiary", "tertiary_link", "unclassified", "residential", "living_street", "service", "road"),
              1: ("track", "path", "footway", "bridleway", "cycleway", "pedestrian", "steps")}
ROAD_NAME = {3: "main road", 2: "minor road", 1: "track or path"}
PLACE_KINDS = ("city", "town", "village", "hamlet", "suburb", "locality")


def grid():
    """The district grid: the 1 km regional grid the risk model already uses, cut into 100 m cells."""
    meta = load_layers()["meta"]
    x0, y0 = meta["origin_xy"]
    k = int(round(meta["cell_m"] / CELL))
    return float(x0), float(y0), int(meta["rows"]) * k, int(meta["cols"]) * k


def received_mb() -> float | None:
    try:
        import psutil
        return psutil.net_io_counters().bytes_recv / 1e6
    except Exception:
        return None


# ---- terrain and land cover ------------------------------------------------------------------------
def fetch_terrain() -> dict:
    x0, y0, rows, cols = grid()
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open(DEM_URL) as src:
            with WarpedVRT(src, crs=f"EPSG:{UTM}", transform=from_origin(x0, y0, CELL, CELL), width=cols, height=rows,
                           resampling=Resampling.average) as vrt:
                elevation = vrt.read(1).astype(np.float32)
        print(f"elevation: {rows} x {cols} cells", flush=True)
        counts = np.zeros((len(COVER_CLASSES), rows, cols), dtype=np.uint8)
        strip = 79                                          # coarse rows per request, to keep memory small
        with rasterio.open(COVER_URL) as src:
            for r in range(0, rows, strip):
                n = min(strip, rows - r)
                fine = from_origin(x0, y0 - r * CELL, CELL / 10, CELL / 10)
                with WarpedVRT(src, crs=f"EPSG:{UTM}", transform=fine, width=cols * 10, height=n * 10,
                               resampling=Resampling.nearest) as vrt:
                    classes = vrt.read(1).reshape(n, 10, cols, 10)
                for k, c in enumerate(COVER_CLASSES):
                    counts[k, r:r + n] = (classes == c).sum(axis=(1, 3))
                print(f"land cover: rows {r} to {r + n} of {rows}", flush=True)
    return {"elevation": elevation, "cover_pct": counts}


# ---- OpenStreetMap ---------------------------------------------------------------------------------
def fetch_osm() -> dict:
    box = f"{REGION['lat_min'] - 0.02},{REGION['lon_min'] - 0.02},{REGION['lat_max'] + 0.02},{REGION['lon_max'] + 0.02}"
    query = f"""[out:json][timeout:240];
(
  way["highway"]({box});
  node["place"~"^({'|'.join(PLACE_KINDS)})$"]({box});
  way["natural"="water"]({box});
  relation["natural"="water"]({box});
  way["waterway"~"^(river|stream|canal)$"]({box});
);
out geom;"""
    last = None
    for attempt in range(6):
        url = OVERPASS[attempt % len(OVERPASS)]
        try:
            r = requests.post(url, data={"data": query}, timeout=300, headers=CLIENT)
            r.raise_for_status()
            answer = r.json()                               # a busy server may answer 200 with an error page: not JSON
            if "elements" not in answer:
                raise ValueError("no elements in the answer")
            RAW_OSM.parent.mkdir(parents=True, exist_ok=True)
            RAW_OSM.write_bytes(r.content)
            print(f"OpenStreetMap: {len(r.content) / 1e6:.1f} MB, {len(answer['elements']):,} elements from {url.split('/')[2]}; "
                  f"data as of {answer.get('osm3s', {}).get('timestamp_osm_base', 'unknown')}", flush=True)
            return answer
        except (requests.RequestException, ValueError) as e:
            last = e
            print(f"  {url.split('/')[2]} failed ({type(e).__name__}: {str(e)[:80]}); trying again in 30 s", flush=True)
            time.sleep(30)
    raise RuntimeError(f"OpenStreetMap could not be fetched: {last}")


def rasterise_osm(osm: dict) -> tuple[dict, list, dict]:
    x0, y0, rows, cols = grid()
    transform = from_origin(x0, y0, CELL, CELL)
    to_utm = Transformer.from_crs(4326, UTM, always_xy=True)

    def line(geometry) -> LineString | None:
        if not geometry or len(geometry) < 2:
            return None
        x, y = to_utm.transform([p["lon"] for p in geometry], [p["lat"] for p in geometry])
        return LineString(list(zip(x, y)))

    class_of = {name: k for k, names in ROAD_CLASS.items() for name in names}
    roads, streams, waters, places = [], [], [], []
    km = {1: 0.0, 2: 0.0, 3: 0.0}
    stats = {"highway_ways": 0, "highway_ways_of_a_kind_we_ignore": 0, "water_areas": 0, "waterways": 0}
    for el in osm["elements"]:
        tags = el.get("tags", {})
        if el["type"] == "node" and tags.get("place") in PLACE_KINDS:
            x, y = to_utm.transform(el["lon"], el["lat"])
            row, col = int((y0 - y) // CELL), int((x - x0) // CELL)
            if 0 <= row < rows and 0 <= col < cols:
                places.append({"name": tags.get("name:en") or tags.get("name") or "", "kind": tags["place"],
                               "lat": round(el["lat"], 5), "lon": round(el["lon"], 5), "row": row, "col": col})
        elif el["type"] == "way" and "highway" in tags:
            stats["highway_ways"] += 1
            k, g = class_of.get(tags["highway"]), line(el.get("geometry"))
            if k is None or g is None:
                stats["highway_ways_of_a_kind_we_ignore"] += 1
                continue
            roads.append((g, k))
            km[k] += g.length / 1000.0
        elif el["type"] == "way" and "waterway" in tags:
            g = line(el.get("geometry"))
            if g is not None:
                streams.append(g)
                stats["waterways"] += 1
        elif el["type"] == "way" and tags.get("natural") == "water":
            g = line(el.get("geometry"))
            if g is not None and g.is_closed and len(g.coords) >= 4:
                waters.append(Polygon(g.coords))
                stats["water_areas"] += 1
        elif el["type"] == "relation" and tags.get("natural") == "water":
            outer = [line(m.get("geometry")) for m in el.get("members", []) if m.get("type") == "way" and m.get("role") != "inner"]
            outer = [g for g in outer if g is not None]
            if outer:
                polys = list(polygonize(unary_union(outer)))
                waters += polys
                stats["water_areas"] += len(polys)

    def burn(shapes, dtype="uint8"):
        # Lines become a chain of cells one cell wide; an area takes the cells whose centre lies in it.
        if not shapes:
            return np.zeros((rows, cols), dtype=dtype)
        return features.rasterize(shapes, out_shape=(rows, cols), transform=transform, fill=0, all_touched=False, dtype=dtype)

    road = burn([(mapping(g), k) for g, k in sorted(roads, key=lambda t: t[1])])        # the higher class is burned last
    stream = burn([(mapping(g), 1) for g in streams]).astype(bool)
    water = burn([(mapping(g), 1) for g in waters if g.is_valid and not g.is_empty]).astype(bool)
    places.sort(key=lambda p: (PLACE_KINDS.index(p["kind"]), p["name"], p["row"], p["col"]))
    stats.update(road_km={ROAD_NAME[k]: round(v, 1) for k, v in km.items()}, places=len(places))
    return {"road": road, "stream": stream, "water_osm": water}, places, stats


# ---- checks and the report -------------------------------------------------------------------------
def checks(layers: dict, places: list, stats: dict) -> tuple[list, dict]:
    x0, y0, rows, cols = grid()
    reports, facts = [], {}
    _, rep = check_grid(layers["elevation"].astype(float), "district elevation, metres", low=0.0, high=2700.0)
    reports.append(rep)
    total = layers["cover_pct"].astype(int).sum(axis=0)
    facts["cells"] = int(rows * cols)
    facts["highest_m"] = float(layers["elevation"].max())
    facts["lowest_m"] = float(layers["elevation"].min())
    facts["cells_with_cover_over_100pct"] = int((total > 100).sum())
    facts["share_of_ground_in_classes_we_do_not_store_pct"] = float(100.0 - total.mean())
    facts["cover_pct_of_district"] = {n: round(float(c.mean()), 2) for n, c in zip(COVER_NAMES, layers["cover_pct"])}
    # the four sheets we already had, cut from the new store
    sites = {}
    for site in SITES:
        t = load_terrain(site)
        ox, oy = t["meta"]["origin_xy"]
        r0, c0 = int(round((y0 - oy) / CELL)), int(round((ox - x0) / CELL))
        elev = layers["elevation"][r0:r0 + 64, c0:c0 + 64].astype(float)
        cover = layers["cover_pct"][:, r0:r0 + 64, c0:c0 + 64] / 100.0
        sites[site] = {"mean_elevation_difference_m": float(np.abs(elev - t["elevation"]).mean()),
                       "largest_elevation_difference_m": float(np.abs(elev - t["elevation"]).max()),
                       "mean_cover_difference": float(np.abs(cover - t["cover"]).mean()),
                       "largest_cover_difference": float(np.abs(cover - t["cover"]).max())}
    facts["against_the_four_sheets"] = sites
    # the 1 km regional layers the risk model uses
    coarse = load_layers()
    k = int(round(coarse["meta"]["cell_m"] / CELL))
    block = layers["elevation"].astype(float).reshape(rows // k, k, cols // k, k).mean(axis=(1, 3))
    facts["against_the_1km_layers_mean_elevation_difference_m"] = float(np.abs(block - coarse["elevation"]).mean())
    if "road" in layers:
        facts["road_cells"] = {ROAD_NAME[c]: int((layers["road"] == c).sum()) for c in (3, 2, 1)}
        facts["cells_with_any_road_pct"] = float(100.0 * (layers["road"] > 0).mean())
        wc_water = layers["cover_pct"][COVER_CLASSES.index(80)] >= 50
        facts["water_cells"] = {"land cover says water": int(wc_water.sum()), "OpenStreetMap says water": int(layers["water_osm"].sum()),
                                "both": int((wc_water & layers["water_osm"]).sum())}
        facts["stream_cells"] = int(layers["stream"].sum())
        by_kind = {}
        for p in places:
            by_kind[p["kind"]] = by_kind.get(p["kind"], 0) + 1
        facts["places"] = by_kind
        facts["places_without_a_name"] = int(sum(1 for p in places if not p["name"]))
        built = layers["cover_pct"][COVER_CLASSES.index(50)]
        towns = [p for p in places if p["kind"] in ("city", "town")]
        facts["towns_on_built_up_ground"] = f"{sum(1 for p in towns if built[max(p['row'] - 5, 0):p['row'] + 6, max(p['col'] - 5, 0):p['col'] + 6].max() >= 20)} of {len(towns)}"
        facts["openstreetmap"] = stats
    return reports, facts


def write_report(reports: list, facts: dict, meta: dict) -> None:
    md = ["# The district at 100 m: what was fetched and what the checks found", "",
          f"Written by `scripts/fetch_district_data.py` on {meta['fetched_local']}. Nothing here is typed by hand.", "",
          "## What it is", "",
          f"The Nilgiris district and the country around it, {meta['rows']} by {meta['cols']} cells of 100 m ({meta['rows'] / 10:.0f} km "
          f"north to south, {meta['cols'] / 10:.0f} km east to west), on the same grid as the four sheets and the 1 km risk map. "
          "The rectangle also takes in parts of Wayanad and Nilambur in Kerala and Bandipur in Karnataka. With it a fire can be",
          "planned anywhere in the rectangle, not only on four sheets.", "",
          "| Layer | Source | Licence |", "|---|---|---|",
          "| Elevation | Copernicus DEM GLO-30, averaged from 30 m to 100 m | free to use with attribution |",
          "| Land-cover share per cell, eight classes | ESA WorldCover 2021 v200, counted from 10 m pixels | CC BY 4.0 |",
          "| Road class, water bodies, streams, named places | OpenStreetMap through the Overpass API | ODbL, © OpenStreetMap contributors |", "",
          "## Size", "",
          f"- Kept in the repository: `data/real/district_100m.npz` {meta['store_mb']:.1f} MB and `data/real/district_places.json` "
          f"{meta['places_kb']:.0f} KB.",
          f"- OpenStreetMap answer as received: {meta.get('osm_mb', 0):.1f} MB (kept outside git in `data/raw/osm/`)."]
    if meta.get("received_mb") is not None:
        md.append(f"- This machine received about {meta['received_mb']:.0f} MB in total while the fetch ran (every program counted).")
    md += ["", "## Checks", ""] + [r.to_markdown() for r in reports]
    md += [f"- Highest cell {facts['highest_m']:.0f} m, lowest {facts['lowest_m']:.0f} m. Doddabetta, the highest peak, is 2,637 m; "
           "a 100 m cell average sits a little below a summit.",
           f"- Cells whose land-cover shares add to more than 100 %: {facts['cells_with_cover_over_100pct']}.",
           f"- Ground in classes we do not store (snow, mangrove, moss): {facts['share_of_ground_in_classes_we_do_not_store_pct']:.3f} %.",
           f"- Against the 1 km layers the risk model uses: mean elevation difference "
           f"{facts['against_the_1km_layers_mean_elevation_difference_m']:.2f} m.", "",
           "The four sheets we already had, cut out of the new store and compared cell by cell. They are close and not",
           "identical: the source images are re-projected in one piece here and in four small pieces there, and the",
           "re-projection rounds slightly differently. The four sheets keep their own files, so no earlier result moves.", "",
           "| Sheet | Elevation difference, m: mean | largest | Land-cover share difference: mean | largest |", "|---|---|---|---|---|"]
    md += [f"| {s} | {v['mean_elevation_difference_m']:.2f} | {v['largest_elevation_difference_m']:.2f} | "
           f"{v['mean_cover_difference']:.4f} | {v['largest_cover_difference']:.2f} |"
           for s, v in facts["against_the_four_sheets"].items()]
    md += ["", "Land cover over the whole district:", "", "| Class | Share of the district |", "|---|---|"]
    md += [f"| {n} | {v:.1f} % |" for n, v in facts["cover_pct_of_district"].items()]
    if "road_cells" in facts:
        o = facts["openstreetmap"]
        md += ["", "## Roads, water and places", "",
               f"{o['highway_ways']:,} road and path segments read; {o['highway_ways_of_a_kind_we_ignore']:,} were of a kind we do not use "
               "(construction, proposed, platforms and the like).", "",
               "| Road class | Length, km | Cells it crosses |", "|---|---|---|"]
        md += [f"| {name} | {o['road_km'][name]:,.0f} | {facts['road_cells'][name]:,} |" for name in ("main road", "minor road", "track or path")]
        w = facts["water_cells"]
        md += ["", f"{facts['cells_with_any_road_pct']:.1f} % of cells have a road or path of some kind.", "",
               f"Water: land cover marks {w['land cover says water']:,} cells as mostly water; OpenStreetMap water bodies cover "
               f"{w['OpenStreetMap says water']:,}; {w['both']:,} are in both. The two sources were made independently, five years "
               f"apart. Streams and rivers cross {facts['stream_cells']:,} cells.", "",
               "Named places: " + ", ".join(f"{v} {k}" for k, v in facts["places"].items()) +
               f". {facts['places_without_a_name']} have no name in the data. Towns that sit on built-up ground in the land-cover "
               f"layer (a cross-check between two independent sources): {facts['towns_on_built_up_ground']}.", ""]
    md += ["## What it is not", "",
           "- OpenStreetMap is drawn by volunteers. Forest tracks and hamlets are certainly missing in places, and we cannot say where.",
           "- A road's class says nothing about its state in the dry season. Speeds on it are our assumption.",
           "- Land cover is from 2021.",
           "- Weather is still held for four places only. A fire elsewhere uses the nearest of them, which can be 30 km away.", ""]
    (ROOT / "docs" / "DISTRICT_DATA.md").write_text("\n".join(md), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", choices=("terrain", "osm"), default=None)
    ap.add_argument("--reuse-osm", action="store_true", help="use data/raw/osm/district_osm.json instead of asking again")
    args = ap.parse_args()
    t0, before = time.perf_counter(), received_mb()
    x0, y0, rows, cols = grid()
    old = dict(np.load(STORE, allow_pickle=False)) if STORE.exists() else {}
    old_meta = json.loads(str(old.pop("meta"))) if "meta" in old else {}
    layers = dict(old)
    if args.only != "osm":
        layers.update(fetch_terrain())
    places, stats = (json.loads(PLACES.read_text(encoding="utf-8")) if PLACES.exists() else []), old_meta.get("openstreetmap", {})
    if args.only != "terrain":
        osm = json.loads(RAW_OSM.read_text(encoding="utf-8")) if args.reuse_osm else fetch_osm()
        osm_layers, places, stats = rasterise_osm(osm)
        layers.update(osm_layers)
        PLACES.write_text("[\n" + ",\n".join(json.dumps(p, ensure_ascii=False) for p in places) + "\n]\n", encoding="utf-8")
    after = received_mb()
    meta = {**old_meta, "crs": f"EPSG:{UTM}", "origin_xy": [x0, y0], "cell_m": CELL, "rows": rows, "cols": cols,
            "cover_classes": list(COVER_CLASSES), "road_classes": ROAD_NAME, "elevation_source": DEM_URL, "cover_source": COVER_URL,
            "osm_source": "OpenStreetMap through the Overpass API; (c) OpenStreetMap contributors, ODbL",
            "openstreetmap": stats, "fetched_utc": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()),
            "fetched_local": time.strftime("%Y-%m-%d %H:%M %z")}
    if RAW_OSM.exists():
        meta["osm_mb"] = RAW_OSM.stat().st_size / 1e6
    if before is not None and after is not None and not args.reuse_osm:
        meta["received_mb"] = old_meta.get("received_mb", 0.0) * (args.only is not None) + (after - before)
    np.savez_compressed(STORE, **layers, meta=json.dumps(meta))
    meta["store_mb"], meta["places_kb"] = STORE.stat().st_size / 1e6, PLACES.stat().st_size / 1e3 if PLACES.exists() else 0.0
    reports, facts = checks(layers, places, stats)
    write_report(reports, facts, meta)
    print(f"done in {time.perf_counter() - t0:.0f} s: {STORE.name} {meta['store_mb']:.1f} MB, {len(places)} places")
    print(json.dumps(facts, indent=1)[:3000])


if __name__ == "__main__":
    main()
