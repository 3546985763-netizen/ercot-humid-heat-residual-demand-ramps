#!/usr/bin/env python3
"""Follow-up tests for mitigation candidates not selected as the main buffer.

This preserves the failed/uncertain candidates: net-VRE gain (B2) and station
dispersion (B3) are tested with alternate horizons, threshold and covariance
choices rather than being dismissed by a single p-value.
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

OUT = ANALYSIS / "deepening" / "mitigation_followup.json"


def interaction(d: pd.DataFrame, ev: pd.Series, h: int, buffer: str, qlabel: str,
                scale: float = 1000.0) -> dict[str, Any]:
    m = d.month.between(5, 9) & d.hour.between(18, 20)
    y = f"stress_{h}"
    z = d.loc[m & d[y].notna()].copy(); z["event"] = ev.loc[z.index].astype(float); z["buffer"] = z[buffer]
    z = z.replace([np.inf, -np.inf], np.nan).dropna(subset=[y, "event", "buffer", "cell", "year", "date"])
    z["b"] = z.buffer / scale; z["int"] = z.event * z.b
    X = pd.concat([z[["event", "b", "int"]].astype(float), pd.get_dummies(z.cell.astype(str), prefix="cell", drop_first=True, dtype=float)], axis=1)
    X = sm.add_constant(X.astype(float), has_constant="add")
    out = {"threshold": qlabel, "horizon": h, "buffer": buffer, "n": int(len(z)), "n_event": int(z.event.sum())}
    for covname, kwargs in [("HC3", {"cov_type": "HC3"}), ("date_cluster", {"cov_type": "cluster", "cov_kwds": {"groups": z.date.to_numpy()}})]:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            f = sm.OLS(z[y].to_numpy(float), X.to_numpy(float)).fit(**kwargs)
        i = list(X.columns).index("int"); ci = f.conf_int()[i]
        out[covname] = {"coef_per_1000": float(f.params[i]), "se": float(f.bse[i]), "ci_low": float(ci[0]), "ci_high": float(ci[1]), "p": float(f.pvalues[i])}
    return out


def main() -> int:
    d = add_ramps(prepare(DEFAULT_PANEL)); d["year"] = d.timestamp_utc.dt.tz_convert("America/Chicago").dt.year; d["cell"] = d.month.astype(str) + "_" + d.hour.astype(str)
    dates = sorted(d.date.unique()); cut = dates[int(len(dates) * .60)]; train = d.loc[d.date < cut]
    # Station spread at t and its change are proxies only; retain them as such.
    wcols = [c for c in d.columns if c.startswith("wind_speed_ms_")]
    d["station_wind_sd"] = d[wcols].std(axis=1); d["station_wind_iqr"] = d[wcols].quantile(.75, axis=1) - d[wcols].quantile(.25, axis=1)
    rows = []
    for qlabel, wbq, wq in [("P90_P20", .90, .20), ("P80_P20", .80, .20), ("P95_P20", .95, .20)]:
        ev, _ = event_mask(d, train, wbq, wq, 0)
        for h in [1, 3, 4]:
            dw = d[f"delta_wind_mw_{h}"]; ds = d[f"delta_solar_mw_{h}"]
            d[f"wind_gain_{h}"] = dw.clip(lower=0); d[f"net_vre_gain_{h}"] = (dw + ds).clip(lower=0)
            for b in [f"wind_gain_{h}", f"net_vre_gain_{h}"]:
                rows.append(interaction(d, ev, h, b, qlabel))
        # Spatial proxy is measured at t and tested with the main 3-h stress.
        for b in ["station_wind_sd", "station_wind_iqr"]:
            rows.append(interaction(d, ev, 3, b, qlabel, scale=1.0))
    result = {"definition": "event×buffer follow-up; cell FE; event counts retained; buffer is a proxy/part of observed path, not causal intervention", "rows": rows,
              "interpretation_rule": "negative interaction supports conditional stress buffering; intervals crossing zero are not treated as refutation; a robust refutation requires a precise interval outside a pre-specified meaningful range"}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"out": str(OUT), "rows": len(rows)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

