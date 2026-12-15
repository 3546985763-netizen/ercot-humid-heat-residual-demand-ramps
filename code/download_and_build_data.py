#!/usr/bin/env python3
"""Download official EIA-930/NOAA inputs and build the study panel.

The script deliberately keeps the official six-month EIA files in data/raw/eia/
and writes only the ERCO rows needed by the study to data/processed/.  NOAA
requests are year-by-year so a failed request can be retried without repeating
the entire download.  No values are imputed in this stage.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import io
import json
import os
from pathlib import Path
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
RAW_EIA = ROOT / "data" / "raw" / "eia"
RAW_NOAA = ROOT / "data" / "raw" / "noaa"
from repo_paths import PREPARED as PROCESSED
BASE_EIA_FILES = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/"
EIA_META = BASE_EIA_FILES + "EIA930_File_List_Meta.csv"
NOAA_API = "https://www.ncei.noaa.gov/access/services/data/v1"

START = dt.date(2019, 1, 1)
END = dt.date(2025, 8, 27)

STATIONS = {
    "COAS": "72243012960",
    "EAST": "72244813972",
    "FWES": "72270023044",
    "NRTH": "72259003927",
    "NCEN": "72256013959",
    "SCEN": "72254013904",
    "SOUT": "72251012924",
    "WEST": "72263023034",
}


def http_get(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "research-reproducibility/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def download_file(url: str, path: Path, retries: int = 3) -> None:
    if path.exists() and path.stat().st_size > 0:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    last = None
    for attempt in range(retries):
        try:
            data = http_get(url)
            path.write_bytes(data)
            return
        except Exception as exc:  # pragma: no cover - network dependent
            last = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"download failed: {url}: {last}")


def eia_files() -> list[str]:
    rows = csv.DictReader(io.StringIO(http_get(EIA_META).decode("utf-8-sig")))
    wanted = []
    for row in rows:
        name = row.get("FILENAME", "")
        desc = row.get("DESCRIPTION", "")
        year = int(row.get("YEAR") or 0)
        period = int(row.get("PERIOD") or 0)
        if desc not in {"BALANCE", "SUBREGION"} or year < START.year or year > END.year:
            continue
        if year == END.year and period == 2:
            # Keep the file: it is the authoritative raw source, then filter rows by END.
            pass
        wanted.append(name)
    return sorted(wanted)


def download_eia() -> list[Path]:
    paths = []
    for name in eia_files():
        path = RAW_EIA / name
        download_file(BASE_EIA_FILES + name, path)
        paths.append(path)
    return paths


def parse_num(value: str) -> float | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def parse_utc_end(value: str) -> dt.datetime:
    return dt.datetime.strptime(value.strip(), "%m/%d/%Y %I:%M:%S %p")


def build_balance(paths: list[Path]) -> Path:
    out = PROCESSED / "eia_erco_balance.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "timestamp_utc", "data_date", "hour_number", "demand_mw", "net_generation_mw",
        "interchange_mw", "solar_mw", "wind_mw", "coal_mw", "gas_mw", "nuclear_mw",
        "hydro_mw", "other_mw", "source_file",
    ]
    seen: set[str] = set()
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for path in paths:
            if "BALANCE" not in path.name:
                continue
            with path.open("r", newline="", encoding="utf-8-sig") as source:
                reader = csv.DictReader(source)
                for row in reader:
                    if row.get("Balancing Authority") != "ERCO":
                        continue
                    ts = parse_utc_end(row["UTC Time at End of Hour"])
                    # The study window is defined by the EIA local operating date;
                    # an evening hour can end on the next UTC calendar day.
                    local_date = dt.datetime.strptime(row["Data Date"].strip(), "%m/%d/%Y").date()
                    if not (START <= local_date <= END):
                        continue
                    key = ts.isoformat()
                    if key in seen:
                        continue
                    seen.add(key)
                    def get(name: str, adjusted: str | None = None) -> str:
                        value = row.get(name, "")
                        if not value and adjusted:
                            value = row.get(adjusted, "")
                        return value
                    writer.writerow({
                        "timestamp_utc": key,
                        "data_date": row.get("Data Date", ""),
                        "hour_number": row.get("Hour Number", ""),
                        "demand_mw": get("Demand (MW)", "Demand (MW) (Adjusted)"),
                        "net_generation_mw": get("Net Generation (MW)", "Net Generation (MW) (Adjusted)"),
                        "interchange_mw": get("Total Interchange (MW)", "Total Interchange (MW) (Adjusted)"),
                        "solar_mw": get("Net Generation (MW) from Solar", "Net Generation (MW) from Solar (Adjusted)"),
                        "wind_mw": get("Net Generation (MW) from Wind", "Net Generation (MW) from Wind (Adjusted)"),
                        "coal_mw": get("Net Generation (MW) from Coal", "Net Generation (MW) from Coal (Adjusted)"),
                        "gas_mw": get("Net Generation (MW) from Natural Gas", "Net Generation (MW) from Natural Gas (Adjusted)"),
                        "nuclear_mw": get("Net Generation (MW) from Nuclear", "Net Generation (MW) from Nuclear (Adjusted)"),
                        "hydro_mw": get("Net Generation (MW) from Hydropower and Pumped Storage", "Net Generation (MW) from Hydropower and Pumped Storage (Adjusted)"),
                        "other_mw": get("Net Generation (MW) from Other Fuel Sources", "Net Generation (MW) from Other Fuel Sources (Adjusted)"),
                        "source_file": path.name,
                    })
    return out


def build_subregion(paths: list[Path]) -> Path:
    out = PROCESSED / "eia_erco_subregion.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = ["timestamp_utc", "subba", "subba_name", "demand_mw", "source_file"]
    seen: set[tuple[str, str]] = set()
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for path in paths:
            if "SUBREGION" not in path.name:
                continue
            with path.open("r", newline="", encoding="utf-8-sig") as source:
                reader = csv.DictReader(source)
                for row in reader:
                    if row.get("Balancing Authority") != "ERCO":
                        continue
                    ts = parse_utc_end(row["UTC Time at End of Hour"])
                    local_date = dt.datetime.strptime(row["Data Date"].strip(), "%m/%d/%Y").date()
                    if not (START <= local_date <= END):
                        continue
                    sub = (row.get("Sub-Region") or "").strip()
                    key = (ts.isoformat(), sub)
                    if key in seen:
                        continue
                    seen.add(key)
                    writer.writerow({
                        "timestamp_utc": ts.isoformat(),
                        "subba": sub,
                        "subba_name": sub,
                        "demand_mw": row.get("Demand (MW)", ""),
                        "source_file": path.name,
                    })
    return out


def download_noaa() -> list[Path]:
    paths = []
    for zone, station in STATIONS.items():
        for year in range(START.year, END.year + 1):
            start = max(START, dt.date(year, 1, 1))
            end = min(END, dt.date(year, 12, 31))
            path = RAW_NOAA / f"{zone}_{station}_{year}.json"
            if not path.exists():
                params = {
                    "dataset": "global-hourly", "stations": station,
                    "startDate": start.isoformat(), "endDate": end.isoformat(),
                    "format": "json",
                }
                url = NOAA_API + "?" + urllib.parse.urlencode(params)
                download_file(url, path, retries=2)
            paths.append(path)
    return paths


def build_noaa(paths: list[Path]) -> Path:
    out = PROCESSED / "noaa_representative_stations.csv"
    fields = ["timestamp_utc", "zone", "station", "tmp_raw", "dew_raw", "wind_raw", "precip_raw", "report_type", "quality_control"]
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for path in paths:
            zone, station, year = path.stem.split("_")
            try:
                rows = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            for row in rows:
                date = row.get("DATE", "")
                if not date:
                    continue
                writer.writerow({
                    "timestamp_utc": date,
                    "zone": zone,
                    "station": station,
                    "tmp_raw": row.get("TMP", ""),
                    "dew_raw": row.get("DEW", ""),
                    "wind_raw": row.get("WND", ""),
                    "precip_raw": row.get("AA1", ""),
                    "report_type": row.get("REPORT_TYPE", ""),
                    "quality_control": row.get("QUALITY_CONTROL", ""),
                })
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eia-only", action="store_true")
    parser.add_argument("--noaa-only", action="store_true")
    parser.add_argument("--download", action="store_true", help="Fetch any missing raw snapshots")
    args = parser.parse_args()
    PROCESSED.mkdir(parents=True, exist_ok=True)
    if not args.noaa_only:
        expected = [
            RAW_EIA / f"EIA930_{kind}_{year}_{half}.csv"
            for kind in ("BALANCE", "SUBREGION")
            for year in range(START.year, END.year + 1)
            for half in ("Jan_Jun", "Jul_Dec")
        ]
        missing = [path for path in expected if not path.is_file()]
        if args.download:
            for path in missing:
                download_file(BASE_EIA_FILES + path.name, path)
        elif missing:
            raise FileNotFoundError(f"Missing included EIA snapshot: {missing[0]}")
        paths = sorted(expected)
        print("EIA raw files", len(paths))
        print("balance", build_balance(paths))
        print("subregion", build_subregion(paths))
    if not args.eia_only:
        paths = (download_noaa() if args.download else
                 [RAW_NOAA / f"{zone}_{station}_{year}.json"
                  for zone, station in STATIONS.items()
                  for year in range(START.year, END.year + 1)])
        print("NOAA raw files", len(paths))
        print("noaa processed", build_noaa(paths))


if __name__ == "__main__":
    main()
