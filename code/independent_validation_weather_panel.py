#!/usr/bin/env python3
"""Cross-check the eight-station weather panel against NOAA ISD.

The study panel uses hourly Open-Meteo Historical Weather values at the eight NOAA station
coordinates.  This script independently aggregates the NOAA Global Hourly
reports to UTC clock hours and compares temperature, dew point, wind speed and
derived Stull wet-bulb values.  It is intentionally stdlib-only so that the
check can be rerun even when the optional modelling environment is unavailable.

This is an alternative-measurement validation (ERA5 assimilates observations),
not a claim that the two sources are causally independent.  No values are
imputed: a row is compared only when both sources provide valid measurements.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path


from repo_paths import ANALYSIS, INPUT_DATA, PAIRED_WEATHER
NOAA_PANEL = INPUT_DATA / "noaa_representative_stations.csv"
ERA_PANEL = INPUT_DATA / "openmeteo_weather.csv"
OUT_CSV = PAIRED_WEATHER
OUT_JSON = ANALYSIS / "independent_validation_weather_panel.json"


def noaa_number(value: str | None, scale: float = 10.0) -> float | None:
    """Parse NOAA's signed integer tenths fields, rejecting sentinels."""
    if not value:
        return None
    try:
        raw = value.split(",", 1)[0].strip()
        number = int(raw) / scale
    except (TypeError, ValueError):
        return None
    # NOAA uses 9999/99999 (and negative analogues) for missing values.
    if abs(number) >= 900:
        return None
    return number


def noaa_wind(value: str | None) -> float | None:
    """Return NOAA WND speed in m/s (fourth token is tenths of m/s)."""
    if not value:
        return None
    parts = value.split(",")
    if len(parts) < 4:
        return None
    return noaa_number(parts[3])


def wet_bulb(temp_c: float, dew_c: float) -> float:
    rh = 100.0 * math.exp(
        17.625 * dew_c / (243.04 + dew_c)
        - 17.625 * temp_c / (243.04 + temp_c)
    )
    rh = max(1.0, min(100.0, rh))
    return (
        temp_c * math.atan(0.151977 * math.sqrt(rh + 8.313659))
        + math.atan(temp_c + rh)
        - math.atan(rh - 1.676331)
        + 0.00391838 * rh**1.5 * math.atan(0.023101 * rh)
        - 4.686035
    )


def hour_key(timestamp: str) -> str:
    # NOAA DATE is ISO-like UTC; retaining the first 13 characters gives a
    # stable clock-hour key and avoids silently converting to local time.
    return timestamp[:13]


def median_or_none(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def load_noaa() -> dict[tuple[str, str], dict[str, float]]:
    """Median duplicate NOAA reports within each zone and UTC hour."""
    grouped: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(
        lambda: defaultdict(list)
    )
    with NOAA_PANEL.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            zone = row.get("zone", "")
            key = (zone, hour_key(row.get("timestamp_utc", "")))
            if not zone or len(key[1]) < 13:
                continue
            temp = noaa_number(row.get("tmp_raw"))
            dew = noaa_number(row.get("dew_raw"))
            wind = noaa_wind(row.get("wind_raw"))
            if temp is not None:
                grouped[key]["temperature_c"].append(temp)
            if dew is not None:
                grouped[key]["dewpoint_c"].append(dew)
            if wind is not None:
                grouped[key]["wind_speed_ms"].append(wind)
    out: dict[tuple[str, str], dict[str, float]] = {}
    for key, fields in grouped.items():
        values = {name: median_or_none(vals) for name, vals in fields.items()}
        # Keep a row when at least one measurement exists; comparisons below
        # require the relevant pair and therefore never impute missing values.
        out[key] = {name: value for name, value in values.items() if value is not None}
    return out


def load_era() -> dict[tuple[str, str], dict[str, float]]:
    out: dict[tuple[str, str], dict[str, float]] = {}
    with ERA_PANEL.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            zone = row.get("zone", "")
            key = (zone, hour_key(row.get("timestamp_utc", "")))
            if not zone or len(key[1]) < 13:
                continue
            values: dict[str, float] = {}
            for name in ("temperature_c", "dewpoint_c", "wind_speed_ms"):
                try:
                    value = float(row[name])
                except (KeyError, TypeError, ValueError):
                    continue
                if math.isfinite(value):
                    values[name] = value
            out[key] = values
    return out


def pearson(xs: list[float], ys: list[float]) -> float:
    if len(xs) < 2:
        return float("nan")
    mx, my = statistics.mean(xs), statistics.mean(ys)
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else float("nan")


def metric(rows: list[dict[str, float]], field: str) -> dict[str, float]:
    pairs = [(r[f"noaa_{field}"], r[f"era_{field}"]) for r in rows if f"noaa_{field}" in r and f"era_{field}" in r]
    if not pairs:
        return {"n": 0, "mae": float("nan"), "pearson_r": float("nan")}
    a, b = zip(*pairs)
    return {
        "n": len(pairs),
        "mae": sum(abs(x - y) for x, y in pairs) / len(pairs),
        "pearson_r": pearson(list(a), list(b)),
    }


def p90_jaccard(rows: list[dict[str, float]]) -> float:
    pairs = [(r["noaa_wetbulb_c"], r["era_wetbulb_c"]) for r in rows if "noaa_wetbulb_c" in r and "era_wetbulb_c" in r]
    if not pairs:
        return float("nan")
    n = len(pairs)
    # ceil(n*0.9) is equivalent to the top 10% event set with ties retained.
    threshold_n = sorted(x for x, _ in pairs)[max(0, math.ceil(0.9 * n) - 1)]
    threshold_e = sorted(y for _, y in pairs)[max(0, math.ceil(0.9 * n) - 1)]
    set_n = {i for i, (x, _) in enumerate(pairs) if x >= threshold_n}
    set_e = {i for i, (_, y) in enumerate(pairs) if y >= threshold_e}
    union = set_n | set_e
    return len(set_n & set_e) / len(union) if union else float("nan")


def main() -> int:
    if not NOAA_PANEL.exists() or not ERA_PANEL.exists():
        raise SystemExit(f"missing input: {NOAA_PANEL} or {ERA_PANEL}")
    noaa = load_noaa()
    era = load_era()
    by_zone: dict[str, list[dict[str, float]]] = defaultdict(list)
    for key in sorted(set(noaa) & set(era)):
        zone, timestamp = key
        n, e = noaa[key], era[key]
        row: dict[str, float] = {"zone": zone, "timestamp_utc": timestamp}  # type: ignore[assignment]
        for field in ("temperature_c", "dewpoint_c", "wind_speed_ms"):
            if field in n and field in e:
                row[f"noaa_{field}"] = n[field]
                row[f"era_{field}"] = e[field]
        if "noaa_temperature_c" in row and "noaa_dewpoint_c" in row:
            row["noaa_wetbulb_c"] = wet_bulb(row["noaa_temperature_c"], row["noaa_dewpoint_c"])
        if "era_temperature_c" in row and "era_dewpoint_c" in row:
            row["era_wetbulb_c"] = wet_bulb(row["era_temperature_c"], row["era_dewpoint_c"])
        by_zone[zone].append(row)

    summary: list[dict[str, object]] = []
    for zone in sorted(by_zone):
        rows = by_zone[zone]
        metrics = {field: metric(rows, field) for field in ("temperature_c", "dewpoint_c", "wind_speed_ms", "wetbulb_c")}
        metrics["wetbulb_p90_jaccard"] = p90_jaccard(rows)  # type: ignore[assignment]
        summary.append({"zone": zone, "n_overlap_hours": len(rows), **metrics})

    all_rows = [row for rows in by_zone.values() for row in rows]
    all_metrics = {field: metric(all_rows, field) for field in ("temperature_c", "dewpoint_c", "wind_speed_ms", "wetbulb_c")}
    all_metrics["wetbulb_p90_jaccard"] = p90_jaccard(all_rows)  # type: ignore[assignment]
    # The pass criterion is deliberately conservative and is a validation
    # diagnostic, not a significance test for the study's effect estimate.
    pass_flag = (
        all_metrics["wetbulb_c"]["mae"] <= 1.5
        and all_metrics["temperature_c"]["pearson_r"] >= 0.90
        and float(all_metrics["wetbulb_p90_jaccard"]) >= 0.60
    )
    result = {
        "source": {
            "noaa_panel": str(NOAA_PANEL),
            "era5_panel": str(ERA_PANEL),
            "noaa_endpoint": "https://www.ncei.noaa.gov/access/services/data/v1",
            "era5_endpoint": "https://archive-api.open-meteo.com/v1/archive",
            "comparison": "median NOAA reports by UTC clock hour vs Open-Meteo default historical reanalysis at same station coordinates",
            "caveat": "Reanalysis assimilates observations; this is alternative-measurement validation, not fully independent causal evidence",
        },
        "retrieved_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "n_noaa_hour_zone": len(noaa),
        "n_era_hour_zone": len(era),
        "n_overlap_hour_zone": len(all_rows),
        "aggregate": all_metrics,
        "by_zone": summary,
        "pass_rule": "aggregate wetbulb MAE <= 1.5 C, temperature Pearson r >= 0.90, P90 wetbulb Jaccard >= 0.60",
        "pass": pass_flag,
    }
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    fields = ["zone", "timestamp_utc", "noaa_temperature_c", "era_temperature_c", "noaa_dewpoint_c", "era_dewpoint_c", "noaa_wind_speed_ms", "era_wind_speed_ms", "noaa_wetbulb_c", "era_wetbulb_c"]
    with OUT_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for zone in sorted(by_zone):
            writer.writerows(by_zone[zone])
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=True), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=True))
    return 0 if pass_flag else 1


if __name__ == "__main__":
    raise SystemExit(main())
