#!/usr/bin/env python3
"""NOAA remeasurement check for the wind-reserve moderation mechanism."""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))
from main_effect_robustness import DEFAULT_PANEL, prepare  # noqa: E402
from mechanism_analysis import add_ramps  # noqa: E402

from repo_paths import ANALYSIS, PAIRED_WEATHER

OUT = ANALYSIS / "deepening" / "moderation_noaa_validation.json"


def main() -> int:
    d = add_ramps(prepare(DEFAULT_PANEL))
    n = pd.read_csv(PAIRED_WEATHER)
    n["timestamp_utc"] = pd.to_datetime(n.timestamp_utc, utc=True, errors="coerce")
    for c in ["noaa_wetbulb_c", "noaa_wind_speed_ms"]: n[c] = pd.to_numeric(n[c], errors="coerce")
    nw = n.groupby("timestamp_utc", as_index=False)[["noaa_wetbulb_c", "noaa_wind_speed_ms"]].median()
    d = d.merge(nw, on="timestamp_utc", how="inner"); d["cell"] = d.month.astype(str) + "_" + d.hour.astype(str); d["year"] = d.timestamp_utc.dt.tz_convert("America/Chicago").dt.year; d["date"] = d.date.astype(str)
    dates = sorted(d.date.unique()); cut = dates[int(len(dates) * .60)]; train = d.loc[d.date < cut]
    wb = float(train.loc[train.month.between(5, 9) & train.hour.between(18, 20), "noaa_wetbulb_c"].quantile(.90)); d["hi"] = (d.noaa_wetbulb_c >= wb).astype(float)
    m = d.month.between(5, 9) & d.stress_3.notna(); q = d.loc[m, ["stress_3", "hi", "noaa_wind_speed_ms", "cell", "date"]].dropna().copy(); q["z"] = (q.noaa_wind_speed_ms - q.noaa_wind_speed_ms.mean()) / q.noaa_wind_speed_ms.std(ddof=0); q["int"] = q.hi * q.z
    X = pd.concat([q[["hi", "z", "int"]].astype(float), pd.get_dummies(q.cell.astype(str), prefix="cell", drop_first=True, dtype=float)], axis=1); X = sm.add_constant(X.astype(float), has_constant="add")
    out = {"overlap_rows": int(len(d)), "n": int(len(q)), "n_high_wetbulb": int(q.hi.sum()), "noaa_wetbulb_p90_c": wb}
    for label, kwargs in [("HC3", {"cov_type": "HC3"}), ("date_cluster", {"cov_type": "cluster", "cov_kwds": {"groups": q.date.to_numpy()}})]:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore"); f = sm.OLS(q.stress_3.to_numpy(float), X.to_numpy(float)).fit(**kwargs)
        i = list(X.columns).index("int"); ci = f.conf_int()[i]; out[label] = {"coef_mw_per_sd": float(f.params[i]), "se": float(f.bse[i]), "ci_low": float(ci[0]), "ci_high": float(ci[1]), "p": float(f.pvalues[i])}
    out["interpretation"] = "NOAA median wind/wet-bulb remeasurement; outcome remains EIA residual stress, so independent measurement rather than fully independent outcome"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"); print(json.dumps({"out": str(OUT), "n": int(len(q))}, ensure_ascii=False)); return 0


if __name__ == "__main__": raise SystemExit(main())

