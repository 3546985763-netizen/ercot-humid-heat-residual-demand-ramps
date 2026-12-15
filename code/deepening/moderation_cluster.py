#!/usr/bin/env python3
"""Date-clustered moderation robustness for the wind-reserve mechanism."""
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

from repo_paths import ANALYSIS

OUT = ANALYSIS / "deepening" / "moderation_cluster.json"


def fit(d: pd.DataFrame, outcome: str, h: int, moderator: str) -> dict:
    y = f"{outcome}_{h}"
    q = d.loc[d.month.between(5, 9) & d[y].notna(), [y, "hi_wetbulb", moderator, "cell", "date"]].dropna().copy()
    q["z"] = (q[moderator] - q[moderator].mean()) / q[moderator].std(ddof=0)
    q["int"] = q.hi_wetbulb * q.z
    X = pd.concat([q[["hi_wetbulb", "z", "int"]].astype(float), pd.get_dummies(q.cell.astype(str), prefix="cell", drop_first=True, dtype=float)], axis=1)
    X = sm.add_constant(X.astype(float), has_constant="add")
    out = {"outcome": outcome, "horizon": h, "moderator": moderator, "n": int(len(q)), "n_dates": int(q.date.nunique()), "n_high_wetbulb": int(q.hi_wetbulb.sum())}
    for label, kwargs in [("HC3", {"cov_type": "HC3"}), ("date_cluster", {"cov_type": "cluster", "cov_kwds": {"groups": q.date.to_numpy()}})]:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            f = sm.OLS(q[y].to_numpy(float), X.to_numpy(float)).fit(**kwargs)
        i = list(X.columns).index("int"); ci = f.conf_int()[i]
        out[label] = {"coef_mw_per_sd": float(f.params[i]), "se": float(f.bse[i]), "ci_low": float(ci[0]), "ci_high": float(ci[1]), "p": float(f.pvalues[i])}
    return out


def main() -> int:
    d = add_ramps(prepare(DEFAULT_PANEL)); d["cell"] = d.month.astype(str) + "_" + d.hour.astype(str)
    train_dates = sorted(d.date.unique()); cut = train_dates[int(len(train_dates) * .60)]; train = d.loc[d.date < cut]
    d["hi_wetbulb"] = (d.wetbulb_c >= train.loc[train.month.between(5, 9) & train.hour.between(18, 20), "wetbulb_c"].quantile(.90)).astype(float)
    wcols = [c for c in d.columns if c.startswith("wind_speed_ms_")]
    d["wind_speed_median_8station"] = d[wcols].median(axis=1); d["wind_speed_mean_8station"] = d[wcols].mean(axis=1); d["wind_speed_p10_8station"] = d[wcols].quantile(.10, axis=1)
    rows = []
    for outcome in ["stress", "stress_dw", "demand_stress"]:
        for h in [1, 3, 4]:
            for mod in ["wind_speed_median_8station", "wind_speed_mean_8station", "wind_speed_p10_8station"]:
                rows.append(fit(d, outcome, h, mod))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"definition": "warm-season high-wetbulb × station-wind interaction, month×hour FE; HC3 and local-date cluster", "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(OUT), "rows": len(rows)}, ensure_ascii=False)); return 0


if __name__ == "__main__": raise SystemExit(main())

