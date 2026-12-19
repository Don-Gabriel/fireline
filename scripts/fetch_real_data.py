"""Fetch real Nilgiris elevation, land cover and weather, and cache them for offline use.

This is the ONLY step that needs the internet. It writes small files under data/real/ and the
simulator then reads those files. Nothing else in the project goes online.

Sources (all open, no account or key):
  elevation   Copernicus DEM GLO-30 (30 m), public bucket copernicus-dem-30m on AWS
  land cover  ESA WorldCover 2021 v200 (10 m), public bucket esa-worldcover on AWS
  weather     Open-Meteo historical archive (ERA5 reanalysis), hourly

Only the pixels inside each 6.4 km site are read (HTTP range requests), not the whole tiles.

usage:  python scripts/fetch_real_data.py [site ...]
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
from fireline.realdata import COVER_CLASSES, DATA_DIR, SITES, UTM  # noqa: E402

DEM_URL = ("https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N{lat:02d}_00_E{lon:03d}_00_DEM/"
           "Copernicus_DSM_COG_10_N{lat:02d}_00_E{lon:03d}_00_DEM.tif")
COVER_URL = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
             "ESA_WorldCover_10m_2021_v200_N{lat:02d}E{lon:03d}_Map.tif")
WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"
YEARS = (2017, 2024)
SEASON_MONTHS = (1, 2, 3, 4)            # the dry season, when the Nilgiris burn
N, CELL = 64, 100.0


def grid_transform(lat: float, lon: float):
    x, y = Transformer.from_crs(4326, UTM, always_xy=True).transform(lon, lat)
    x0 = round(x / CELL) * CELL - N * CELL / 2
    y0 = round(y / CELL) * CELL + N * CELL / 2
    return from_origin(x0, y0, CELL, CELL), (x0, y0)


def fetch_terrain(site: str) -> Path:
    lat, lon = SITES[site]["lat"], SITES[site]["lon"]
    transform, origin = grid_transform(lat, lon)
    dem_url = DEM_URL.format(lat=int(np.floor(lat)), lon=int(np.floor(lon)))
    cover_url = COVER_URL.format(lat=int(np.floor(lat / 3) * 3), lon=int(np.floor(lon / 3) * 3))
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif"):
        with rasterio.open(dem_url) as src:
            with WarpedVRT(src, crs=f"EPSG:{UTM}", transform=transform, width=N, height=N,
                           resampling=Resampling.average) as vrt:
                elevation = vrt.read(1).astype(np.float32)
        fine = from_origin(origin[0], origin[1], CELL / 10, CELL / 10)
        with rasterio.open(cover_url) as src:
            with WarpedVRT(src, crs=f"EPSG:{UTM}", transform=fine, width=N * 10, height=N * 10,
                           resampling=Resampling.nearest) as vrt:
                classes = vrt.read(1)
    blocks = classes.reshape(N, 10, N, 10)
    cover = np.stack([(blocks == c).mean(axis=(1, 3)) for c in COVER_CLASSES]).astype(np.float32)
    meta = {"site": site, "lat": lat, "lon": lon, "crs": f"EPSG:{UTM}", "origin_xy": origin, "cell_m": CELL,
            "elevation_source": dem_url, "cover_source": cover_url, "cover_classes": list(COVER_CLASSES),
            "fetched_utc": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())}
    out = DATA_DIR / f"{site}_terrain.npz"
    np.savez_compressed(out, elevation=elevation, cover=cover, meta=json.dumps(meta))
    return out


def fetch_weather(site: str) -> Path:
    lat, lon = SITES[site]["lat"], SITES[site]["lon"]
    params = {
        "latitude": lat, "longitude": lon, "start_date": f"{YEARS[0]}-01-01", "end_date": f"{YEARS[1]}-12-31",
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,wind_gusts_10m,precipitation",
        "wind_speed_unit": "ms", "timezone": "Asia/Kolkata"}
    for attempt in range(4):
        try:
            r = requests.get(WEATHER_URL, timeout=120, params=params)
            r.raise_for_status()
            break
        except requests.RequestException as e:
            if attempt == 3:
                raise
            print(f"  weather request failed ({type(e).__name__}), retrying in 20 s", flush=True)
            time.sleep(20)
    j = r.json()
    df = pd.DataFrame(j["hourly"])
    df["time"] = pd.to_datetime(df["time"])
    df = df[df["time"].dt.month.isin(SEASON_MONTHS)].reset_index(drop=True)
    out = DATA_DIR / f"{site}_weather.csv"
    df.to_csv(out, index=False)
    (DATA_DIR / f"{site}_weather.json").write_text(json.dumps({
        "site": site, "source": WEATHER_URL, "model_grid_lat": j.get("latitude"), "model_grid_lon": j.get("longitude"),
        "model_grid_elevation_m": j.get("elevation"), "units": j.get("hourly_units"), "timezone": j.get("timezone"),
        "years": YEARS, "months_kept": SEASON_MONTHS, "response_bytes": len(r.content),
        "fetched_utc": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())}, indent=1))
    return out


if __name__ == "__main__":
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for site in (sys.argv[1:] or list(SITES)):
        t = time.perf_counter()
        a = fetch_terrain(site)
        b = fetch_weather(site)
        print(f"{site}: {a.name} {a.stat().st_size / 1024:.0f} KB, {b.name} {b.stat().st_size / 1024:.0f} KB "
              f"({time.perf_counter() - t:.0f} s)", flush=True)
