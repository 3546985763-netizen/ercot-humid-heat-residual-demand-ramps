"""Cross-check EIA-930 subregion load against ERCOT's public daily display.

The fixture in data/raw is transcribed from the official ERCOT HTML display.
EIA's hourly period is queried in UTC; the three Central Standard Time
hour-ending rows on 2024-12-31 therefore map to 07:00--09:00 UTC.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


from repo_paths import ANALYSIS, INPUT_DATA, RAW as RAW_DIR
RAW = RAW_DIR / "ercot_official_20241231_sample.csv"
OUT_DIR = RESULT_DIR = ANALYSIS
EIA_ENDPOINT = "https://api.eia.gov/v2/electricity/rto/region-sub-ba-data/data/"
ZONE_MAP = {
    "COAS": "COAST",
    "EAST": "EAST",
    "FWES": "FAR_WEST",
    "NRTH": "NORTH",
    "NCEN": "NORTH_C",
    "SOUT": "SOUTHERN",
    "SCEN": "SOUTH_C",
    "WEST": "WEST",
}
ZONES = list(ZONE_MAP.values())


def read_fixture() -> list[dict[str, str]]:
    with RAW.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fetch_eia() -> list[dict[str, str]]:
    params = {
        "api_key": os.environ.get("EIA_API_KEY", "DEMO_KEY"),
        "frequency": "hourly",
        "data[0]": "value",
        "facets[parent][]": "ERCO",
        "start": "2024-12-31T07",
        "end": "2024-12-31T09",
        "sort[0][column]": "period",
        "sort[0][direction]": "asc",
        "length": "100",
    }
    request = urllib.request.Request(
        EIA_ENDPOINT + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": "research-replication/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    return payload["response"]["data"]


def cached_eia_rows() -> list[dict[str, str]]:
    periods = {f"2024-12-31T{hour:02d}:00:00" for hour in (7, 8, 9)}
    with (INPUT_DATA / "eia_erco_subregion.csv").open(newline="", encoding="utf-8") as stream:
        return [{"period": row["timestamp_utc"][:13], "subba": row["subba"], "value": row["demand_mw"]}
                for row in csv.DictReader(stream) if row["timestamp_utc"] in periods]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-eia", action="store_true", help="Query EIA instead of using the bundled EIA-930 extract")
    args = parser.parse_args()
    fixture = read_fixture()
    eia_rows = fetch_eia() if args.live_eia else cached_eia_rows()
    by_key = {(r["period"], r["subba"]): float(r["value"]) for r in eia_rows}
    comparison: list[dict[str, object]] = []
    abs_errors: list[float] = []
    official_values: list[float] = []
    eia_values: list[float] = []

    for row in fixture:
        # Official display uses CST hour-ending.  Dec 31 is outside DST,
        # so HE 0100/0200/0300 correspond to 07/08/09 UTC.
        he = int(row["hour_ending"][:2])
        utc_period = f"2024-12-31T{he + 6:02d}"
        for subba, zone in ZONE_MAP.items():
            official = float(row[zone])
            eia = by_key[(utc_period, subba)]
            error = eia - official
            abs_errors.append(abs(error))
            official_values.append(official)
            eia_values.append(eia)
            comparison.append(
                {
                    "oper_day": row["oper_day"],
                    "hour_ending": row["hour_ending"],
                    "utc_period": utc_period,
                    "subba": subba,
                    "ercot_zone": zone,
                    "ercot_official_mwh": official,
                    "eia_value_mwh": eia,
                    "difference_mwh": round(error, 4),
                }
            )

    # Pearson correlation without a third-party dependency.
    n = len(eia_values)
    mean_e = sum(eia_values) / n
    mean_o = sum(official_values) / n
    cov = sum((x - mean_e) * (y - mean_o) for x, y in zip(eia_values, official_values))
    var_e = sum((x - mean_e) ** 2 for x in eia_values)
    var_o = sum((y - mean_o) ** 2 for y in official_values)
    corr = cov / (var_e * var_o) ** 0.5
    metrics = {
        "source_url": fixture[0]["source_url"],
        "eia_endpoint": EIA_ENDPOINT,
        "eia_input": "live subregion API" if args.live_eia else "bundled EIA-930 subregion flat-file extract",
        "n_hours": len(fixture),
        "n_zone_cells": n,
        "timezone_mapping": "America/Chicago CST HE 0100-0300 -> EIA UTC 07:00-09:00",
        "max_abs_difference_mwh": max(abs_errors),
        "mean_abs_difference_mwh": sum(abs_errors) / n,
        "pearson_r": corr,
        "pass_rule": "max_abs_difference_mwh <= 1.0 and pearson_r >= 0.999",
        "pass": max(abs_errors) <= 1.0 and corr >= 0.999,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    with (OUT_DIR / "independent_validation_ercot.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=comparison[0].keys())
        writer.writeheader()
        writer.writerows(comparison)
    with (RESULT_DIR / "independent_validation_ercot.json").open("w", encoding="utf-8") as f:
        json.dump({"metrics": metrics, "sample": comparison}, f, ensure_ascii=False, indent=2)
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    return 0 if metrics["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
