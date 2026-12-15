#!/usr/bin/env python3
"""Pre-specified sensitivity checks for the deep mechanism analysis.

This file does not replace the registered month×hour specification.  It adds
calendar-year fixed effects and date-clustered inference to reveal whether the
solar-transition path is partly a fleet/vintage time trend.  It also records a
date-clustered version of the high-wet-bulb × station-wind moderation result.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))
from main_effect_robustness import DEFAULT_PANEL, event_mask, prepare  # noqa: E402
from mechanism_analysis import add_ramps  # noqa: E402

from repo_paths import ANALYSIS

OUT = ANALYSIS / "deepening" / "mechanism_sensitivity.json"


def fit(y: pd.Series, event: pd.Series, q: pd.DataFrame, cluster: bool = False) -> dict[str, Any]:
    x = pd.DataFrame({"event": event.astype(float).to_numpy(), "cell": q.cell.astype(str).to_numpy(),
                      "year": q.year.astype(str).to_numpy(), "date": q.date.astype(str).to_numpy()})
    x["y"] = pd.to_numeric(y, errors="coerce").to_numpy()
    x = x.replace([np.inf, -np.inf], np.nan).dropna()
    X = pd.concat([x[["event"]], pd.get_dummies(x.cell, prefix="cell", drop_first=True, dtype=float),
                   pd.get_dummies(x.year, prefix="year", drop_first=True, dtype=float)], axis=1)
    X = sm.add_constant(X.astype(float), has_constant="add")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if cluster:
            f = sm.OLS(x.y.to_numpy(float), X.to_numpy(float)).fit(cov_type="cluster", cov_kwds={"groups": x.date.to_numpy()})
        else:
            f = sm.OLS(x.y.to_numpy(float), X.to_numpy(float)).fit(cov_type="HC3")
    i = list(X.columns).index("event")
    ci = f.conf_int()[i]
    return {"n": int(len(x)), "n_dates": int(x.date.nunique()), "coef": float(f.params[i]), "se": float(f.bse[i]),
            "ci_low": float(ci[0]), "ci_high": float(ci[1]), "p": float(f.pvalues[i]), "covariance": "date_cluster" if cluster else "HC3"}


def moderation_fit(d: pd.DataFrame, cluster: bool = False) -> dict[str, Any]:
    q = d.loc[d.month.between(5, 9) & d.stress_3.notna(), ["stress_3", "hi_wetbulb", "wind_speed_median_8station", "cell", "year", "date"]].dropna().copy()
    q["zwind"] = (q.wind_speed_median_8station - q.wind_speed_median_8station.mean()) / q.wind_speed_median_8station.std(ddof=0)
    q["interaction"] = q.hi_wetbulb * q.zwind
    pieces = [q[["hi_wetbulb", "zwind", "interaction"]].astype(float),
              pd.get_dummies(q.cell.astype(str), prefix="cell", drop_first=True, dtype=float),
              pd.get_dummies(q.year.astype(str), prefix="year", drop_first=True, dtype=float)]
    X = sm.add_constant(pd.concat(pieces, axis=1).astype(float), has_constant="add")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if cluster:
            f = sm.OLS(q.stress_3.to_numpy(float), X.to_numpy(float)).fit(cov_type="cluster", cov_kwds={"groups": q.date.to_numpy()})
        else:
            f = sm.OLS(q.stress_3.to_numpy(float), X.to_numpy(float)).fit(cov_type="HC3")
    i = list(X.columns).index("interaction"); ci = f.conf_int()[i]
    return {"n": int(len(q)), "n_dates": int(q.date.nunique()), "n_high_wetbulb": int(q.hi_wetbulb.sum()),
            "interaction_coef_mw_per_sd": float(f.params[i]), "se": float(f.bse[i]), "ci_low": float(ci[0]), "ci_high": float(ci[1]),
            "p": float(f.pvalues[i]), "covariance": "date_cluster" if cluster else "HC3"}


def main() -> int:
    d = add_ramps(prepare(DEFAULT_PANEL))
    d["year"] = d.timestamp_utc.dt.tz_convert("America/Chicago").dt.year
    d["cell"] = d.month.astype(str) + "_" + d.hour.astype(str)
    dates = sorted(d.date.unique()); cut = dates[int(len(dates) * .60)]; train = d.loc[d.date < cut]
    ev, info = event_mask(d, train, .90, .20, 0)
    d["event"] = ev.astype(bool)
    d["hi_wetbulb"] = (d.wetbulb_c >= train.loc[train.month.between(5, 9) & train.hour.between(18, 20), "wetbulb_c"].quantile(.90)).astype(float)
    wcols = [c for c in d.columns if c.startswith("wind_speed_ms_")]
    d["wind_speed_median_8station"] = d[wcols].median(axis=1)
    out: dict[str, Any] = {"definition": "P90/P20, month×hour + calendar-year FE sensitivity; primary panel unchanged", "event_info": info, "components": [], "moderation": []}
    m = d.month.between(5, 9) & d.hour.between(18, 20)
    for h in [1, 3, 4]:
        s = d.loc[m & d[f"delta_R_dws_{h}"].notna()].copy()
        for label, col in [("delta_demand", f"delta_demand_mw_{h}"), ("delta_wind", f"delta_wind_mw_{h}"), ("delta_solar", f"delta_solar_mw_{h}"), ("stress", f"stress_{h}")]:
            out["components"].append({"horizon": h, "path": label, "hc3_year_fe": fit(s[col], s.event, s, False), "date_cluster_year_fe": fit(s[col], s.event, s, True)})
    out["moderation"] = [{"hc3_year_fe": moderation_fit(d, False), "date_cluster_year_fe": moderation_fit(d, True)}]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"out": str(OUT), "n_components": len(out["components"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

