#!/usr/bin/env python3
"""Auxiliary coefficient-attenuation audit for the D-W-S path decomposition."""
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
from main_effect_robustness import DEFAULT_PANEL, event_mask, prepare  # noqa: E402
from mechanism_analysis import add_ramps  # noqa: E402

from repo_paths import ANALYSIS

OUT = ANALYSIS / "deepening" / "path_attenuation.json"


def main() -> int:
    d = add_ramps(prepare(DEFAULT_PANEL)); dates = sorted(d.date.unique()); cut = dates[int(len(dates) * .60)]; train = d.loc[d.date < cut]
    ev, _ = event_mask(d, train, .90, .20, 0); d["event"] = ev.astype(float); d["cell"] = d.month.astype(str) + "_" + d.hour.astype(str)
    m = d.month.between(5, 9) & d.hour.between(18, 20) & d.stress_3.notna()
    q = d.loc[m, ["stress_3", "event", "cell", "delta_demand_mw_3", "delta_wind_mw_3", "delta_solar_mw_3"]].dropna().copy()
    out = {"n": int(len(q)), "n_event": int(q.event.sum()), "models": []}
    for label, controls in [("event_only", []), ("plus_delta_demand", ["delta_demand_mw_3"]), ("plus_all_components", ["delta_demand_mw_3", "delta_wind_mw_3", "delta_solar_mw_3"])]:
        X = pd.concat([q[["event"] + controls].astype(float), pd.get_dummies(q.cell.astype(str), prefix="cell", drop_first=True, dtype=float)], axis=1)
        X = sm.add_constant(X.astype(float), has_constant="add")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            f = sm.OLS(q.stress_3.to_numpy(float), X.to_numpy(float)).fit(cov_type="HC3")
        i = list(X.columns).index("event"); ci = f.conf_int()[i]
        out["models"].append({"model": label, "event_coef_mw": float(f.params[i]), "se": float(f.bse[i]), "ci_low": float(ci[0]), "ci_high": float(ci[1]), "p": float(f.pvalues[i]), "controls": controls})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"); print(json.dumps({"out": str(OUT)}, ensure_ascii=False)); return 0


if __name__ == "__main__": raise SystemExit(main())

