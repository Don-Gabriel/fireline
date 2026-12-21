"""Optional NASA FIRMS VIIRS heat reports. A point is a prompt for human review only."""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import io
import json
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import requests

from . import district
from .live import IST

MAX_BYTES = 4_000_000
CODES = {"l": "low", "n": "nominal", "h": "high"}


def _path():
    return Path(os.getenv("FIRELINE_FIRMS_CACHE", Path(__file__).resolve().parents[1] / "data/live/firms.json"))


def parse(text, now):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), strict=True)
    if not {"latitude", "longitude", "acq_date", "acq_time", "confidence"}.issubset(reader.fieldnames or []):
        raise ValueError("Missing VIIRS columns")
    rows, cols = district.shape()
    hits = {}
    for row in reader:
        lat, lon = float(row["latitude"]), float(row["longitude"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Bad location")
        clock = row["acq_time"].strip().zfill(4)
        if len(clock) != 4 or not clock.isdigit():
            raise ValueError("Bad acquisition time")
        stamp = datetime.strptime(row["acq_date"] + " " + clock, "%Y-%m-%d %H%M").replace(tzinfo=timezone.utc)
        if not timedelta(0) <= now - stamp <= timedelta(hours=24) or not district.inside(lat, lon):
            continue
        confidence = CODES.get(row["confidence"].strip().lower())
        if not confidence:
            raise ValueError("Expected VIIRS confidence code")
        r, c = district.cell_of(lat, lon)
        hits[stamp, lat, lon] = dict(time=stamp.astimezone(IST).isoformat(timespec="minutes"),
                                    lat=lat, lon=lon, x=(c+0.5)/cols, y=(r+0.5)/rows, confidence=confidence)
    return [hits[k] for k in sorted(hits, reverse=True)]


def _download(key):
    b = district.bounds()
    box = ",".join(f"{b[k]:.5f}" for k in ("lon_min", "lat_min", "lon_max", "lat_max"))
    url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/VIIRS_NOAA20_NRT/{box}/2"
    with requests.get(url, timeout=(4, 10), stream=True, allow_redirects=False) as response:
        response.raise_for_status()
        buf = bytearray()
        for chunk in response.iter_content(65536):
            buf.extend(chunk)
            if len(buf) > MAX_BYTES:
                raise ValueError("Response too large")
        return buf.decode("utf-8-sig")


def status(now=None):
    now = now or datetime.now(timezone.utc)
    missing = dict(have=False, stale=True, points=[], text="No satellite check stored.", fetched_at=None)
    try:
        path = _path()
        if path.stat().st_size > MAX_BYTES * 2:
            return missing
        data = json.loads(path.read_text(encoding="utf-8"))
        fetched = datetime.fromisoformat(data["fetched"])
        age = (now - fetched).total_seconds() / 3600
        if age < 0 or not math.isfinite(age) or data["source"] not in ("Local CSV", "NOAA-20"):
            return missing
        points = parse(data["csv"], now)
    except (ValueError, OSError, TypeError, KeyError, AttributeError, csv.Error, OverflowError):
        return missing
    stamp = fetched.astimezone(IST).strftime("%d %b %H:%M IST")
    label = f"{data['source']} checked {stamp}." + (" Out of date." if age >= 6 else "")
    return dict(have=True, points=points, stale=age >= 6, text=label, fetched_at=data["fetched"])


def refresh(now=None):
    now = now or datetime.now(timezone.utc)
    def fallback(reason):
        return dict(**status(now), ok=False, reason=reason)

    tmp = None
    try:
        file = os.getenv("FIRELINE_FIRMS_CSV")
        key = os.getenv("FIRMS_MAP_KEY", "").strip()
        if file:
            if Path(file).stat().st_size > MAX_BYTES:
                return fallback("Choose a smaller regional CSV (under 4 MB).")
            text = Path(file).read_text(encoding="utf-8-sig")
        elif os.getenv("FIRELINE_OFFLINE") == "1":
            return fallback("Offline mode. Use a local VIIRS CSV or mark a report by hand.")
        elif key and key.isalnum():
            text = _download(key)
        else:
            return fallback("Set FIRMS_MAP_KEY or FIRELINE_FIRMS_CSV on the server, or mark a report by hand.")
        parse(text, now)
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as f:
            tmp = Path(f.name)
            json.dump(dict(fetched=now.isoformat(), source="Local CSV" if file else "NOAA-20", csv=text), f)
        tmp.replace(path)
        return dict(**status(now), ok=True, reason="")
    except (ValueError, TypeError, AttributeError, OSError, csv.Error, OverflowError, requests.RequestException):
        return fallback("Could not read a valid VIIRS report. Previous check retained.")
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
