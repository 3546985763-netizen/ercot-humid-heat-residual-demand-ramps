#!/usr/bin/env python3
"""Independent NOAA-wet-bulb remeasurement check for the solar path."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))
from main_effect_robustness import DEFAULT_PANEL, cell_adjusted_bootstrap, hc3, prepare  # noqa: E402

from repo_paths import ANALYSIS, PAIRED_WEATHER

OUT = ANALYSIS / "deepening" / "mechanism_noaa_validation.json"


def main() -> int:
    d = prepare(DEFAULT_PANEL)
    noaa = pd.read_csv(PAIRED_WEATHER)
    noaa["timestamp_utc"] = pd.to_datetime(noaa.timestamp_utc, utc=True, errors="coerce")
    noaa["noaa_wetbulb_c"] = pd.to_numeric(noaa.noaa_wetbulb_c, errors="coerce")
    nw = noaa.groupby("timestamp_utc", as_index=False).noaa_wetbulb_c.mean()
    d = d.merge(nw, on="timestamp_utc", how="inner")
    d["cell"] = d.month.astype(str) + "_" + d.hour.astype(str); d["date"] = d.date.astype(str)
    dates = sorted(d.date.unique()); cut = dates[int(len(dates) * .60)]; train = d.loc[d.date < cut]
    warm = train.month.between(5, 9) & train.hour.between(18, 20)
    wb_cut = float(train.loc[warm, "noaa_wetbulb_c"].quantile(.90))
    cuts = train.groupby(["month", "hour"]).wind_mw.quantile(.20)
    wind_cut = pd.Series(pd.MultiIndex.from_frame(d[["month", "hour"]]).map(cuts), index=d.index).fillna(float(train.wind_mw.quantile(.20)))
    ev = d.month.between(5, 9) & d.hour.between(18, 20) & d.noaa_wetbulb_c.ge(wb_cut) & d.wind_mw.le(wind_cut)
    ts = pd.to_datetime(d.timestamp_utc, utc=True); ds = d.solar_mw.shift(-3) - d.solar_mw; span = (ts.shift(-3) - ts).dt.total_seconds().div(3600); ds = ds.where(span.eq(3))
    m = d.month.between(5, 9) & d.hour.between(18, 20) & ds.notna(); q = d.loc[m, ["date", "cell", "month", "hour"]].copy(); q["event"] = ev.loc[q.index].astype(bool); q["value"] = ds.loc[q.index]
    q = q.dropna(subset=["value"]); h = hc3(q.rename(columns={"value": "_v"}), "_v"); b = cell_adjusted_bootstrap(q, "value", 3000, 2601)
    out = {"source": "NOAA Global Hourly remeasurement aggregated by UTC hour", "overlap_rows": int(len(d)), "wb_cut_noaa_c": wb_cut, "n_rows": int(len(q)), "n_event": int(q.event.sum()), "hc3": h, "cell_date_block": b, "interpretation": "independent weather remeasurement of the F3 exposure; solar and load remain the same EIA series, so this is not a fully independent outcome replication"}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8"); print(json.dumps({"out": str(OUT), "n_event": int(q.event.sum()), "n_rows": int(len(q))}, ensure_ascii=False)); return 0


if __name__ == "__main__": raise SystemExit(main())

