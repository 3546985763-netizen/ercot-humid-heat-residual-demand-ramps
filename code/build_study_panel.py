#!/usr/bin/env python3
"""Build the hourly ERCOT/weather panel used by the core analysis."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd

from repo_paths import PREPARED
START = pd.Timestamp("2019-06-01T00:00:00Z")
END = pd.Timestamp("2025-08-27T23:00:00Z")
ZONES = ["COAS", "EAST", "FWES", "NRTH", "NCEN", "SCEN", "SOUT", "WEST"]


def wet_bulb(temp: pd.Series, dew: pd.Series) -> pd.Series:
    rh = 100.0 * np.exp(17.625 * dew / (243.04 + dew) - 17.625 * temp / (243.04 + temp))
    rh = rh.clip(lower=1.0, upper=100.0)
    return (temp * np.arctan(0.151977 * np.sqrt(rh + 8.313659))
            + np.arctan(temp + rh) - np.arctan(rh - 1.676331)
            + 0.00391838 * rh ** 1.5 * np.arctan(0.023101 * rh) - 4.686035)


def main() -> None:
    balance = pd.read_csv(PREPARED / "eia_erco_balance.csv")
    balance["timestamp_utc"] = pd.to_datetime(balance["timestamp_utc"], utc=True)
    balance = balance.set_index("timestamp_utc").sort_index()
    balance = balance.loc[(balance.index >= START) & (balance.index <= END), ["demand_mw"]].apply(pd.to_numeric, errors="coerce")

    fuel = pd.read_csv(PREPARED / "eia_erco_fuel.csv")
    fuel["timestamp_utc"] = pd.to_datetime(fuel["period"], utc=True)
    fuel["value"] = pd.to_numeric(fuel["value"], errors="coerce")
    fuel = fuel.loc[(fuel.timestamp_utc >= START) & (fuel.timestamp_utc <= END)]
    fuel_wide = fuel.pivot_table(index="timestamp_utc", columns="fueltype", values="value", aggfunc="first")
    fuel_wide = fuel_wide.rename(columns={"WND": "wind_mw", "SUN": "solar_mw"})[["wind_mw", "solar_mw"]]

    sub = pd.read_csv(PREPARED / "eia_erco_subregion.csv")
    sub["timestamp_utc"] = pd.to_datetime(sub["timestamp_utc"], utc=True)
    sub["demand_mw"] = pd.to_numeric(sub["demand_mw"], errors="coerce")
    sub = sub.loc[(sub.timestamp_utc >= START) & (sub.timestamp_utc <= END) & sub.demand_mw.notna()]
    sub_wide = sub.pivot_table(index="timestamp_utc", columns="subba", values="demand_mw", aggfunc="first")
    sub_wide = sub_wide.rename(columns={z: f"zone_{z}_demand_mw" for z in ZONES})

    weather = pd.read_csv(PREPARED / "openmeteo_weather.csv")
    weather["timestamp_utc"] = pd.to_datetime(weather["timestamp_utc"], utc=True)
    for col in ["temperature_c", "dewpoint_c", "wind_speed_ms", "precipitation_mm"]:
        weather[col] = pd.to_numeric(weather[col], errors="coerce")
    weather["wetbulb_c"] = wet_bulb(weather["temperature_c"], weather["dewpoint_c"])
    weather = weather.loc[(weather.timestamp_utc >= START) & (weather.timestamp_utc <= END)]
    weather_wide = weather.pivot_table(index="timestamp_utc", columns="zone", values=["temperature_c", "dewpoint_c", "wind_speed_ms", "precipitation_mm", "wetbulb_c"], aggfunc="mean")
    weather_wide.columns = [f"{a}_{b}" for a, b in weather_wide.columns]
    for source, target in [("wetbulb_c", "wetbulb_c"), ("temperature_c", "tmp_c"), ("dewpoint_c", "dew_c"), ("wind_speed_ms", "wind_speed_mps"), ("precipitation_mm", "precip_mm")]:
        cols = [f"{source}_{z}" for z in ZONES if f"{source}_{z}" in weather_wide]
        weather_wide[target] = weather_wide[cols].mean(axis=1)

    panel = balance.join(fuel_wide, how="inner").join(sub_wide, how="inner").join(weather_wide, how="inner")
    panel = panel.reset_index().sort_values("timestamp_utc")
    required = ["demand_mw", "wind_mw", "solar_mw", "wetbulb_c"] + [f"zone_{z}_demand_mw" for z in ZONES]
    before = len(panel)
    panel = panel.dropna(subset=required).reset_index(drop=True)
    panel["R_mw"] = panel["demand_mw"] - panel["wind_mw"] - panel["solar_mw"]
    local = panel["timestamp_utc"].dt.tz_convert("America/Chicago")
    panel["local_timestamp"] = local.astype(str)
    panel["local_hour"] = local.dt.hour
    panel["local_date"] = local.dt.date.astype(str)
    out = PREPARED / "study_panel.csv"
    panel.to_csv(out, index=False)
    summary = {"source": "EIA-930 + EIA fuel-type API + Open-Meteo default historical reanalysis", "start_requested": str(START), "end_requested": str(END), "start_actual": str(panel.timestamp_utc.min()), "end_actual": str(panel.timestamp_utc.max()), "rows_before_complete_case": int(before), "rows_complete": int(len(panel)), "zones": ZONES, "required_fields": required, "subregion_2019_note": "2019-01 through 2019-05 subregion demand is missing in the official file; complete-case panel begins 2019-06."}
    (PREPARED / "study_panel_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
