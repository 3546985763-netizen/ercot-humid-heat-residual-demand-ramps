"""Validate the NOAA wet-bulb exposure measurement against Open-Meteo ERA5.

This is a measurement validation, not a claim that reanalysis is fully
independent of observations.  It checks whether the primary temperature,
dew-point and derived wet-bulb ranking are stable under a second source.
"""

from __future__ import annotations

import json
import math
import os
import statistics
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


from repo_paths import EXPLORATORY, RAW as RAW_DIR

OUT_DIR = RESULT_DIR = EXPLORATORY
NOAA_ENDPOINT = "https://www.ncei.noaa.gov/access/services/data/v1"
OPEN_METEO_ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"
STATION = "72243012960"
LATITUDE = 29.98438
LONGITUDE = -95.36072


def get_json(url: str, params: dict[str, object]) -> tuple[object, str]:
    query = urllib.parse.urlencode(params)
    full_url = url + "?" + query
    request = urllib.request.Request(full_url, headers={"User-Agent": "research-replication/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response), full_url


def numeric_field(value: str | None) -> float | None:
    if not value:
        return None
    try:
        number = int(value.split(",", 1)[0]) / 10.0
    except (ValueError, TypeError):
        return None
    return None if abs(number) > 900 else number


def relative_humidity(temp_c: float, dew_c: float) -> float:
    a, b = 17.625, 243.04
    return 100.0 * math.exp(a * dew_c / (b + dew_c) - a * temp_c / (b + temp_c))


def wet_bulb_stull(temp_c: float, rh: float) -> float:
    # Stull (2011) approximation, used identically for both sources.
    return (
        temp_c * math.atan(0.151977 * math.sqrt(rh + 8.313659))
        + math.atan(temp_c + rh)
        - math.atan(rh - 1.676331)
        + 0.00391838 * rh ** 1.5 * math.atan(0.023101 * rh)
        - 4.686035
    )


def pearson(xs: list[float], ys: list[float]) -> float:
    mx, my = statistics.mean(xs), statistics.mean(ys)
    numerator = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    denominator = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return numerator / denominator if denominator else float("nan")


def main() -> int:
    noaa, noaa_url = get_json(
        NOAA_ENDPOINT,
        {
            "dataset": "global-hourly",
            "stations": STATION,
            "startDate": "2024-07-01",
            "endDate": "2024-07-02",
            "format": "json",
        },
    )
    open_meteo, open_url = get_json(
        OPEN_METEO_ENDPOINT,
        {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "start_date": "2024-07-01",
            "end_date": "2024-07-02",
            "hourly": "temperature_2m,dew_point_2m,wind_speed_10m,precipitation",
            "timezone": "UTC",
        },
    )
    assert isinstance(noaa, list)
    assert isinstance(open_meteo, dict)
    hourly = open_meteo["hourly"]

    # NOAA has multiple reports per clock hour; use the median valid report.
    grouped: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for record in noaa:
        hour = record["DATE"][:13]
        for source_field, target in (("TMP", "temperature_noaa"), ("DEW", "dewpoint_noaa")):
            value = numeric_field(record.get(source_field))
            if value is not None:
                grouped[hour][target].append(value)

    rows: list[dict[str, object]] = []
    for i, timestamp in enumerate(hourly["time"]):
        hour = timestamp[:13]
        if not grouped[hour]["temperature_noaa"] or not grouped[hour]["dewpoint_noaa"]:
            continue
        t_noaa = statistics.median(grouped[hour]["temperature_noaa"])
        d_noaa = statistics.median(grouped[hour]["dewpoint_noaa"])
        t_era = float(hourly["temperature_2m"][i])
        d_era = float(hourly["dew_point_2m"][i])
        wb_noaa = wet_bulb_stull(t_noaa, relative_humidity(t_noaa, d_noaa))
        wb_era = wet_bulb_stull(t_era, relative_humidity(t_era, d_era))
        rows.append(
            {
                "timestamp_utc": timestamp,
                "temperature_noaa_c": t_noaa,
                "temperature_era5_c": t_era,
                "dewpoint_noaa_c": d_noaa,
                "dewpoint_era5_c": d_era,
                "wetbulb_noaa_c": wb_noaa,
                "wetbulb_era5_c": wb_era,
            }
        )

    def metric(field_a: str, field_b: str) -> dict[str, float]:
        a = [float(row[field_a]) for row in rows]
        b = [float(row[field_b]) for row in rows]
        return {"n": len(a), "mae": sum(abs(x - y) for x, y in zip(a, b)) / len(a), "pearson_r": pearson(a, b)}

    metrics = {
        "station": STATION,
        "coordinates": [LATITUDE, LONGITUDE],
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "noaa_url": noaa_url,
        "open_meteo_url": open_url,
        "temperature": metric("temperature_noaa_c", "temperature_era5_c"),
        "dewpoint": metric("dewpoint_noaa_c", "dewpoint_era5_c"),
        "wetbulb": metric("wetbulb_noaa_c", "wetbulb_era5_c"),
        "event_rule": "within each source, top 10% of 48 hourly wet-bulb values",
    }
    wb_n = [float(row["wetbulb_noaa_c"]) for row in rows]
    wb_e = [float(row["wetbulb_era5_c"]) for row in rows]
    threshold_n = sorted(wb_n)[int(0.1 * len(wb_n))]
    threshold_e = sorted(wb_e)[int(0.1 * len(wb_e))]
    set_n = {i for i, value in enumerate(wb_n) if value >= threshold_n}
    set_e = {i for i, value in enumerate(wb_e) if value >= threshold_e}
    metrics["wetbulb_p90_thresholds_c"] = {"noaa": threshold_n, "era5": threshold_e}
    metrics["wetbulb_p90_jaccard"] = len(set_n & set_e) / len(set_n | set_e)
    metrics["pass_rule"] = "wetbulb MAE <= 1.5 C, temperature r >= 0.90, P90 Jaccard >= 0.70"
    metrics["pass"] = (
        metrics["wetbulb"]["mae"] <= 1.5
        and metrics["temperature"]["pearson_r"] >= 0.90
        and metrics["wetbulb_p90_jaccard"] >= 0.70
    )

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "noaa_houston_20240701_02.json").write_text(json.dumps(noaa, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "openmeteo_houston_20240701_02.json").write_text(json.dumps(open_meteo, ensure_ascii=False), encoding="utf-8")
    with (OUT_DIR / "independent_validation_openmeteo.csv").open("w", encoding="utf-8") as f:
        f.write(",".join(rows[0].keys()) + "\n")
        for row in rows:
            f.write(",".join(str(row[key]) for key in rows[0].keys()) + "\n")
    (RESULT_DIR / "independent_validation_openmeteo.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    return 0 if metrics["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
