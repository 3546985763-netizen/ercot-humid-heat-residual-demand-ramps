#!/usr/bin/env python3
"""Fetch the two ERCOT renewable fuel series needed for the residual-demand proxy.

The EIA six-month balance files expose demand and aggregate net generation but
not the fuel-type rows.  This small, restartable API client therefore requests
only ERCO/WND and ERCO/SUN, one half-year at a time, and keeps the exact JSON
responses under data/raw/eia_api.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
from pathlib import Path
import time
import urllib.parse
import urllib.request

from repo_paths import PREPARED, ROOT
RAW = ROOT / "data" / "raw" / "eia_api"
OUT = PREPARED / "eia_erco_fuel.csv"
ENDPOINT = "https://api.eia.gov/v2/electricity/rto/fuel-type-data/data/"
START = dt.date(2019, 1, 1)
END = dt.date(2025, 8, 27)


def half_years(start: dt.date, end: dt.date):
    cursor = dt.date(start.year, 1 if start.month <= 6 else 7, 1)
    while cursor <= end:
        if cursor.month == 1:
            nxt = dt.date(cursor.year, 7, 1)
            chunk_end = dt.date(cursor.year, 6, 30)
        else:
            nxt = dt.date(cursor.year + 1, 1, 1)
            chunk_end = dt.date(cursor.year, 12, 31)
        yield max(cursor, start), min(chunk_end, end)
        cursor = nxt


def fetch(fuel: str, begin: dt.date, finish: dt.date, retries: int = 4) -> dict:
    params = {
        "api_key": os.environ.get("EIA_API_KEY", "DEMO_KEY"),
        "frequency": "hourly",
        "data[0]": "value",
        "facets[respondent][]": "ERCO",
        "facets[fueltype][]": fuel,
        "start": begin.isoformat() + "T00",
        "end": finish.isoformat() + "T23",
        "sort[0][column]": "period",
        "sort[0][direction]": "asc",
        "length": "10000",
    }
    url = ENDPOINT + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-reproducibility/1.0"})
            with urllib.request.urlopen(req, timeout=90) as response:
                return json.load(response)
        except Exception as exc:
            last = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"EIA request failed for {fuel} {begin}--{finish}: {last}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Fetch missing raw snapshots")
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict[str, str]] = []
    for fuel in ("WND", "SUN"):
        for begin, finish in half_years(START, END):
            tag = f"{begin:%Y%m%d}_{finish:%Y%m%d}"
            path = RAW / f"fuel_{fuel}_{tag}.json"
            if path.exists() and path.stat().st_size > 100:
                payload = json.loads(path.read_text(encoding="utf-8"))
            elif args.download:
                payload = fetch(fuel, begin, finish)
                payload.get("request", {}).get("params", {}).pop("api_key", None)
                path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            else:
                raise FileNotFoundError(f"Missing included EIA fuel snapshot: {path}")
            rows = payload.get("response", {}).get("data", [])
            if not rows:
                raise RuntimeError(f"No rows for {fuel} {begin}--{finish}")
            all_rows.extend(rows)
            print(f"{fuel} {begin}--{finish}: {len(rows)} rows")

    # Deduplicate on the stable EIA keys, sort for reproducibility, and keep
    # the raw fields needed to audit the proxy.
    keys = ("period", "respondent", "fueltype")
    unique = {tuple(row.get(k, "") for k in keys): row for row in all_rows}
    rows = sorted(unique.values(), key=lambda r: (r.get("period", ""), r.get("fueltype", "")))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fields = ["period", "respondent", "respondent-name", "fueltype", "type-name", "value", "value-units"]
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({k: row.get(k, "") for k in fields} for row in rows)
    print(f"wrote {OUT} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
