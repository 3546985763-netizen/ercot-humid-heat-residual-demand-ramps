#!/usr/bin/env python3
"""Download and flatten the hourly Open-Meteo archive used for weather exposure.

The NOAA station API is report-level and ends on 2025-08-27.  The ERA5 archive
provides a reproducible continuous panel; NOAA observations are retained for
the independent measurement check in independent_validation_openmeteo.py.
"""
from __future__ import annotations

import concurrent.futures
import argparse
import csv
import datetime as dt
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request

from repo_paths import PREPARED, ROOT
RAW = ROOT / "data" / "raw" / "openmeteo"
OUT = PREPARED / "openmeteo_weather.csv"
START, END = "2019-06-01", "2025-08-27"
ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"
STATIONS = {
    "COAS": (29.98438, -95.36072, "72243012960"),
    "EAST": (32.359, -95.404, "72244813972"),
    "FWES": (31.812, -106.377, "72270023044"),
    "NRTH": (32.897, -97.022, "72259003927"),
    "NCEN": (31.618, -97.228, "72256013959"),
    "SCEN": (30.183, -97.680, "72254013904"),
    "SOUT": (27.773, -97.513, "72251012924"),
    "WEST": (31.352, -100.495, "72263023034"),
}


def fetch(zone: str, lat: float, lon: float, station: str) -> Path:
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / f"{zone}_{station}_{START}_{END}.json"
    if path.exists() and path.stat().st_size > 1000:
        return path
    params = {"latitude": lat, "longitude": lon, "start_date": START,
              "end_date": END, "hourly": "temperature_2m,dew_point_2m,wind_speed_10m,precipitation",
              "timezone": "UTC", "wind_speed_unit": "ms"}
    url = ENDPOINT + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-reproducibility/1.0"})
            with urllib.request.urlopen(req, timeout=180) as response:
                payload = json.load(response)
            payload["_retrieval"] = {"url": url, "retrieved_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                                     "zone": zone, "station": station}
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            return path
        except Exception as exc:
            last = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Open-Meteo download failed for {zone}: {last}")


def build(paths: list[Path]) -> None:
    rows = []
    for path in paths:
        payload = json.loads(path.read_text(encoding="utf-8"))
        meta, hourly = payload["_retrieval"], payload["hourly"]
        for i, timestamp in enumerate(hourly["time"]):
            rows.append({"timestamp_utc": timestamp, "zone": meta["zone"], "station": meta["station"],
                         "temperature_c": hourly["temperature_2m"][i], "dewpoint_c": hourly["dew_point_2m"][i],
                         "wind_speed_ms": hourly["wind_speed_10m"][i], "precipitation_mm": hourly["precipitation"][i]})
    rows.sort(key=lambda r: (r["timestamp_utc"], r["zone"]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fields = ["timestamp_utc", "zone", "station", "temperature_c", "dewpoint_c", "wind_speed_ms", "precipitation_mm"]
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)
    print(f"wrote {OUT} rows={len(rows)} zones={len(paths)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Fetch missing raw snapshots")
    args = parser.parse_args()
    if args.download:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(fetch, zone, *station) for zone, station in STATIONS.items()]
            paths = [future.result() for future in futures]
    else:
        paths = [RAW / f"{zone}_{station}_{START}_{END}.json"
                 for zone, (_, _, station) in STATIONS.items()]
    build(paths)


if __name__ == "__main__":
    main()
