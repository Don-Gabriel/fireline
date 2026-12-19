"""Fetch historical fire detections and 1 km terrain layers for the wider Nilgiris region.

Like fetch_real_data.py, this is a one-off online step; its output is cached under data/real/
and everything else reads those files offline.

Sources (open, no account or key):
  fire detections  NASA FIRMS country yearly summaries (MODIS 1 km and VIIRS S-NPP 375 m)
  elevation        Copernicus DEM GLO-30
  land cover       ESA WorldCover 2021 v200

The India-wide yearly files are streamed and only rows inside the region are kept.

usage:  python scripts/fetch_fire_records.py [modis] [viirs] [layers]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import requests
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fireline.realdata import COVER_CLASSES, DATA_DIR, UTM  # noqa: E402
from fireline.region import REGION, YEARS                    # noqa: E402

FIRMS = {"modis": "https://firms.modaps.eosdis.nasa.gov/data/country/modis/{y}/modis_{y}_India.csv",
         "viirs": "https://firms.modaps.eosdis.nasa.gov/data/country/viirs-snpp/{y}/viirs-snpp_{y}_India.csv"}
DEM_URL = ("https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N11_00_E076_00_DEM/"
           "Copernicus_DSM_COG_10_N11_00_E076_00_DEM.tif")
COVER_URL = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
             "ESA_WorldCover_10m_2021_v200_N09E075_Map.tif")


def fetch_fires(sensor: str) -> None:
    lat0, lat1, lon0, lon1 = REGION["lat_min"], REGION["lat_max"], REGION["lon_min"], REGION["lon_max"]
    kept, log = [], []
    parts = DATA_DIR / "_parts"                               # one file per year, so a dropped connection costs one year
    parts.mkdir(exist_ok=True)
    for year in range(YEARS[0], YEARS[1] + 1):
        url = FIRMS[sensor].format(y=year)
        part, part_log = parts / f"fires_{sensor}_{year}.csv", parts / f"fires_{sensor}_{year}.json"
        if part.exists() and part_log.exists():
            kept.append(pd.read_csv(part, dtype=str))
            log.append(json.loads(part_log.read_text()))
            print(f"  {sensor} {year}: already fetched, {len(kept[-1])} in region", flush=True)
            continue
        for attempt in range(5):
            t, n_bytes, n_rows, rows = time.perf_counter(), 0, 0, []
            try:
                with requests.get(url, stream=True, timeout=120) as r:
                    r.raise_for_status()
                    lines = r.iter_lines(decode_unicode=True)
                    header = next(lines).split(",")
                    for line in lines:
                        n_bytes += len(line) + 1
                        n_rows += 1
                        a = line.split(",", 2)
                        try:
                            la, lo = float(a[0]), float(a[1])
                        except ValueError:
                            continue
                        if lat0 <= la <= lat1 and lon0 <= lo <= lon1:
                            rows.append(line.split(","))
                break
            except (requests.RequestException, StopIteration) as e:
                if attempt == 4:
                    raise
                print(f"  {sensor} {year}: {type(e).__name__} after {n_bytes / 1e6:.0f} MB, retrying", flush=True)
                time.sleep(15)
        df = pd.DataFrame(rows, columns=header)
        entry = {"year": year, "url": url, "rows_in_file": n_rows, "rows_kept": len(df), "megabytes_read": round(n_bytes / 1e6, 1)}
        df.to_csv(part, index=False)
        part_log.write_text(json.dumps(entry))
        kept.append(df)
        log.append(entry)
        print(f"  {sensor} {year}: {n_rows} rows in India file, {len(df)} in region, {n_bytes / 1e6:.1f} MB, "
              f"{time.perf_counter() - t:.0f} s", flush=True)
    out = pd.concat(kept, ignore_index=True)
    out.to_csv(DATA_DIR / f"fires_{sensor}.csv", index=False)
    (DATA_DIR / f"fires_{sensor}.json").write_text(json.dumps({
        "sensor": sensor, "region": REGION, "files": log, "rows": len(out),
        "fetched_utc": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())}, indent=1))
    print(f"{sensor}: {len(out)} detections kept -> fires_{sensor}.csv", flush=True)


def fetch_layers() -> None:
    """Elevation, slope and land-cover shares on the region's 1 km grid."""
    tf = Transformer.from_crs(4326, UTM, always_xy=True)
    xs, ys = tf.transform([REGION["lon_min"], REGION["lon_max"], REGION["lon_min"], REGION["lon_max"]],
                          [REGION["lat_min"], REGION["lat_min"], REGION["lat_max"], REGION["lat_max"]])
    cell = REGION["cell_m"]
    x0, y1 = np.floor(min(xs) / cell) * cell, np.ceil(max(ys) / cell) * cell
    cols, rows = int(np.ceil((max(xs) - x0) / cell)), int(np.ceil((y1 - min(ys)) / cell))
    k = 4                                                     # terrain is analysed at cell/4 (250 m), then averaged
    fine = from_origin(x0, y1, cell / k, cell / k)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open(DEM_URL) as src:
            with WarpedVRT(src, crs=f"EPSG:{UTM}", transform=fine, width=cols * k, height=rows * k,
                           resampling=Resampling.average) as vrt:
                dem = vrt.read(1).astype(float)
        sample = from_origin(x0, y1, cell / 10, cell / 10)    # land cover sampled every 100 m: 100 samples per cell
        with rasterio.open(COVER_URL) as src:
            with WarpedVRT(src, crs=f"EPSG:{UTM}", transform=sample, width=cols * 10, height=rows * 10,
                           resampling=Resampling.nearest) as vrt:
                classes = vrt.read(1)
    step = cell / k
    dz_e, dz_n = np.gradient(dem, step, axis=1), -np.gradient(dem, step, axis=0)
    slope = np.degrees(np.arctan(np.hypot(dz_e, dz_n)))
    sunward = np.clip((dz_n + dz_e) / np.sqrt(2.0), -1.0, 1.0)             # positive = faces south-west

    def block(a, n, fn):
        return fn(a.reshape(rows, n, cols, n), axis=(1, 3))

    cover = np.stack([block(classes == c, 10, np.mean) for c in COVER_CLASSES]).astype(np.float32)
    meta = {"crs": f"EPSG:{UTM}", "origin_xy": [float(x0), float(y1)], "cell_m": cell, "rows": rows, "cols": cols,
            "region": REGION, "cover_classes": list(COVER_CLASSES), "elevation_source": DEM_URL,
            "cover_source": COVER_URL, "fetched_utc": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())}
    np.savez_compressed(DATA_DIR / "region_layers.npz", elevation=block(dem, k, np.mean).astype(np.float32),
                        relief=(block(dem, k, np.max) - block(dem, k, np.min)).astype(np.float32),
                        slope=block(slope, k, np.mean).astype(np.float32),
                        sunward=block(sunward, k, np.mean).astype(np.float32), cover=cover, meta=json.dumps(meta))
    print(f"layers: {rows} x {cols} cells of {cell:.0f} m -> region_layers.npz", flush=True)


if __name__ == "__main__":
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    todo = sys.argv[1:] or ["layers", "modis", "viirs"]
    if "layers" in todo:
        fetch_layers()
    for sensor in ("modis", "viirs"):
        if sensor in todo:
            fetch_fires(sensor)
