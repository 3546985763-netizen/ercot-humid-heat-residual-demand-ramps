#!/usr/bin/env python3
"""Mechanism audit for the ERCOT compound heat/low-wind ramp result.

This module is deliberately separate from the registered RQ1 scripts.  It
reuses the frozen training-only event rule and computes (i) the exact
``D-W-S`` ramp decomposition, (ii) an information-rich equivalence test of a
wind-collapse pathway, and (iii) a weather moderation test that can be used
as a mitigation mechanism.  Every estimate is retained, including weak or
contradictory paths; no result is selected by p-value alone.

Outputs
-------
``analysis/results/deepening/mechanism_results.json``
``analysis/results/deepening/component_contrasts.csv``
``analysis/results/deepening/wind_equivalence.csv``
``analysis/results/deepening/moderation_results.csv``

The script uses only the checked-in ``study_panel.csv``.  Thresholds are
estimated on the first 60 percent of dates, matching the primary analysis.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import ttest_ind

# The script is executed as ``python analysis/deepening/...``; expose the
# sibling analysis directory before importing the shared RQ1 helpers.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from main_effect_robustness import (
    DEFAULT_PANEL,
    block_bootstrap,
    cell_adjusted_bootstrap,
    event_mask,
    hc3,
    prepare,
)


from repo_paths import ANALYSIS

OUT = ANALYSIS / "deepening"


def add_ramps(d: pd.DataFrame, horizons: tuple[int, ...] = (1, 3, 4)) -> pd.DataFrame:
    """Add strict consecutive-hour component ramps and stress outcomes."""
    out = d.copy()
    for h in horizons:
        span = (out["timestamp_utc"].shift(-h) - out["timestamp_utc"]).dt.total_seconds() / 3600
        good = span.eq(h)
        for c in ("demand_mw", "wind_mw", "solar_mw", "R_dws", "R_dw"):
            name = f"delta_{c}_{h}"
            out[name] = out[c].shift(-h) - out[c]
            out.loc[~good, name] = np.nan
        out[f"stress_{h}"] = -out[f"delta_R_dws_{h}"]
        out[f"stress_dw_{h}"] = -out[f"delta_R_dw_{h}"]
        out[f"demand_stress_{h}"] = -out[f"delta_demand_mw_{h}"]
    return out


def sample_for_event(d: pd.DataFrame, ev: pd.Series, horizon: int) -> pd.DataFrame:
    base = d["month"].between(5, 9) & d["hour"].between(18, 20)
    y = f"delta_R_dws_{horizon}"
    s = d.loc[base & d[y].notna()].copy()
    s["event"] = ev.loc[s.index].astype(bool)
    s["cell"] = s["month"].astype(str) + "_" + s["hour"].astype(str)
    s["date"] = s["date"].astype(str)
    return s


def contrast_one(s: pd.DataFrame, col: str, n_boot: int = 3000, seed: int = 42) -> dict[str, Any]:
    """Welch, month-hour HC3, and cell-adjusted date bootstrap for a path."""
    q = s[["date", "event", "cell", col]].dropna().rename(columns={col: "value"})
    a = q.loc[q["event"], "value"].to_numpy(float)
    b = q.loc[~q["event"], "value"].to_numpy(float)
    if len(a) and len(b):
        wt = ttest_ind(a, b, equal_var=False, nan_policy="omit")
        welch = {
            "event_mean": float(np.mean(a)),
            "nonevent_mean": float(np.mean(b)),
            "difference_event_minus_nonevent": float(np.mean(a) - np.mean(b)),
            "t": float(wt.statistic),
            "p_two_sided": float(wt.pvalue),
        }
    else:
        welch = {"event_mean": np.nan, "nonevent_mean": np.nan,
                 "difference_event_minus_nonevent": np.nan, "t": np.nan,
                 "p_two_sided": np.nan}
    # ``hc3`` expects event/cell and a value column; it preserves the same
    # fixed-effect specification used by the primary RQ1 analysis.
    q_h = q.rename(columns={"value": "_v"})
    h = hc3(q_h, "_v")
    boot = cell_adjusted_bootstrap(q, "value", n_boot, seed)
    return {"n_event": int(len(a)), "n_nonevent": int(len(b)),
            "welch": welch, "hc3_month_hour": h,
            "cell_adjusted_date_bootstrap": boot}


def component_analysis(d: pd.DataFrame, train: pd.DataFrame, n_boot: int = 3000) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Exact ΔD/ΔW/ΔS decomposition under prespecified event variants."""
    specs = [
        ("P90_P20_main", 0.90, 0.20, (1, 3, 4)),
        ("P80_P20_threshold", 0.80, 0.20, (3,)),
        ("P90_P30_threshold", 0.90, 0.30, (3,)),
        ("P95_P20_threshold", 0.95, 0.20, (3,)),
    ]
    rows: list[dict[str, Any]] = []
    detail: list[dict[str, Any]] = []
    for j, (name, wbq, wq, hs) in enumerate(specs):
        ev, info = event_mask(d, train, wbq, wq, 0)
        for h in hs:
            s = sample_for_event(d, ev, h)
            paths = {
                "delta_demand": f"delta_demand_mw_{h}",
                "delta_wind": f"delta_wind_mw_{h}",
                "delta_solar": f"delta_solar_mw_{h}",
                "signed_residual_ramp": f"delta_R_dws_{h}",
                "stress": f"stress_{h}",
            }
            out: dict[str, Any] = {"spec": name, "wb_quantile": wbq,
                                   "wind_quantile": wq, "horizon_hours": h,
                                   "wetbulb_cut_c": info["wetbulb_cut_c"],
                                   "event_n": int(s["event"].sum()),
                                   "nonevent_n": int((~s["event"]).sum())}
            for label, col in paths.items():
                z = contrast_one(s, col, n_boot, 100 + j * 20 + h)
                # Keep a compact row for CSV and a complete result for JSON.
                rows.append({
                    "spec": name, "horizon_hours": h, "path": label,
                    "event_n": z["n_event"], "nonevent_n": z["n_nonevent"],
                    "difference_event_minus_nonevent": z["welch"]["difference_event_minus_nonevent"],
                    "welch_p": z["welch"]["p_two_sided"],
                    "hc3_coefficient": z["hc3_month_hour"].get("coefficient", np.nan),
                    "hc3_ci_low": z["hc3_month_hour"].get("ci_low", np.nan),
                    "hc3_ci_high": z["hc3_month_hour"].get("ci_high", np.nan),
                    "hc3_p": z["hc3_month_hour"].get("p_two_sided", np.nan),
                    "cell_boot_ci_low": z["cell_adjusted_date_bootstrap"]["ci_low"],
                    "cell_boot_ci_high": z["cell_adjusted_date_bootstrap"]["ci_high"],
                    "cell_boot_p": z["cell_adjusted_date_bootstrap"]["p_two_sided"],
                })
                out[label] = z
            # Algebraic check: stress = -ΔD + ΔW + ΔS exactly up to rounding.
            out["identity_check_difference_mw"] = (
                out["stress"]["welch"]["difference_event_minus_nonevent"]
                - (-out["delta_demand"]["welch"]["difference_event_minus_nonevent"]
                   + out["delta_wind"]["welch"]["difference_event_minus_nonevent"]
                   + out["delta_solar"]["welch"]["difference_event_minus_nonevent"])
            )
            detail.append(out)
    return rows, detail


def pooled_wind_equivalence(d: pd.DataFrame, train: pd.DataFrame, n_boot: int = 3000) -> list[dict[str, Any]]:
    """Test the wind-collapse prediction with an a-priori ±500 MW/h margin.

    The collapse hypothesis predicts an event-minus-nonevent difference in
    forward wind change below -500 MW/h.  We average the 1-, 3-, and 4-hour
    changes after converting each to MW/h.  This avoids selecting one horizon
    post hoc while preventing repeated-hour pseudo-replication.  A 95% CI
    wholly inside [-500, 500] is reported as equivalence (TOST-style).
    """
    out: list[dict[str, Any]] = []
    specs = [("P90_P20", .90, .20), ("P80_P20", .80, .20),
             ("P90_P30", .90, .30), ("P90_P10", .90, .10),
             ("P95_P20", .95, .20)]
    for j, (name, wbq, wq) in enumerate(specs):
        ev, info = event_mask(d, train, wbq, wq, 0)
        base = d["month"].between(5, 9) & d["hour"].between(18, 20)
        s = d.loc[base].copy()
        s["event"] = ev.loc[s.index].astype(bool)
        s["cell"] = s["month"].astype(str) + "_" + s["hour"].astype(str)
        s["date"] = s["date"].astype(str)
        wcols = [f"delta_wind_mw_{h}" for h in (1, 3, 4)]
        # Convert cumulative change to per-hour change before averaging.
        s["wind_change_mw_per_h"] = (s[wcols[0]] + s[wcols[1]] / 3.0 + s[wcols[2]] / 4.0) / 3.0
        q = s[["date", "event", "cell", "wind_change_mw_per_h"]].dropna()
        z = contrast_one(q, "wind_change_mw_per_h", n_boot, 500 + j)
        lo = z["cell_adjusted_date_bootstrap"]["ci_low"]
        hi = z["cell_adjusted_date_bootstrap"]["ci_high"]
        out.append({"spec": name, "wb_quantile": wbq, "wind_quantile": wq,
                    "wetbulb_cut_c": info["wetbulb_cut_c"],
                    "practical_equivalence_margin_mw_per_h": 500.0,
                    "wind_collapse_prediction": "difference <= -500 MW/h",
                    "equivalence_criterion": "95% cell-adjusted date-block CI entirely within [-500, 500]",
                    **z, "equivalent_to_zero_at_margin": bool(np.isfinite(lo) and np.isfinite(hi) and lo > -500 and hi < 500)})
    return out


def demand_persistence_refutation(d: pd.DataFrame, train: pd.DataFrame, n_boot: int = 3000) -> list[dict[str, Any]]:
    """Audit the positive thermal-load-persistence prediction.

    The pre-specified meaningful positive path is 20% of the registered
    1,534.7 MW stress contrast (306.94 MW in the *demand-ramp* direction).
    A confidence interval whose upper endpoint is below this bound rejects a
    meaningful positive persistence path; it does not prove that humidity has
    no effect or that all building-thermal theories fail.
    """
    margin = 0.20 * 1534.7
    specs = [("P90_P20_h1", .90, .20, 1), ("P90_P20_h3", .90, .20, 3),
             ("P90_P20_h4", .90, .20, 4), ("P80_P20_h3", .80, .20, 3),
             ("P90_P30_h3", .90, .30, 3), ("P95_P20_h3", .95, .20, 3)]
    out: list[dict[str, Any]] = []
    for j, (name, wbq, wq, h) in enumerate(specs):
        ev, info = event_mask(d, train, wbq, wq, 0)
        s = sample_for_event(d, ev, h)
        z = contrast_one(s, f"delta_demand_mw_{h}", n_boot, 900 + j)
        hc = z["hc3_month_hour"]; bb = z["cell_adjusted_date_bootstrap"]
        out.append({"spec": name, "wb_quantile": wbq, "wind_quantile": wq, "horizon_hours": h,
                    "event_n": z["n_event"], "meaningful_positive_threshold_mw": margin,
                    "prediction": "event demand ramp is at least +20% of registered stress contrast (>=306.94 MW)",
                    "hc3": hc, "cell_adjusted_date_block": bb,
                    "upper_below_meaningful_threshold_hc3": bool(np.isfinite(hc.get("ci_high", np.nan)) and hc["ci_high"] < margin),
                    "upper_below_meaningful_threshold_block": bool(np.isfinite(bb.get("ci_high", np.nan)) and bb["ci_high"] < margin),
                    "interpretation": "rejects a large positive demand-persistence path only; not a zero-effect test"})
    return out


def moderation_fit(d: pd.DataFrame, outcome: str, moderator: str, horizon: int,
                   warm_only: bool = True) -> dict[str, Any]:
    """HC3 heat × wind-speed moderation with month×hour fixed effects."""
    ix = d["month"].between(5, 9) if warm_only else pd.Series(True, index=d.index)
    y = f"{outcome}_{horizon}"
    q = d.loc[ix & d[y].notna(), ["cell", "hi_wetbulb", moderator, y]].dropna().copy()
    if q.empty:
        return {"n": 0, "error": "empty sample"}
    q["z_moderator"] = (q[moderator] - q[moderator].mean()) / q[moderator].std(ddof=0)
    q["interaction"] = q["hi_wetbulb"] * q["z_moderator"]
    X = pd.concat([q[["hi_wetbulb", "z_moderator", "interaction"]],
                   pd.get_dummies(q["cell"], prefix="cell", drop_first=True, dtype=float)], axis=1)
    X = sm.add_constant(X, has_constant="add")
    fit = sm.OLS(q[y].astype(float), X).fit(cov_type="HC3")
    ci = fit.conf_int().loc["interaction"]
    return {"n": int(len(q)), "n_high_wetbulb": int(q["hi_wetbulb"].sum()),
            "moderator_mean": float(q[moderator].mean()),
            "moderator_sd": float(q[moderator].std(ddof=0)),
            "interaction_coefficient_mw_per_sd": float(fit.params["interaction"]),
            "se_hc3": float(fit.bse["interaction"]),
            "ci_low": float(ci.iloc[0]), "ci_high": float(ci.iloc[1]),
            "p_two_sided": float(fit.pvalues["interaction"]),
            "high_wetbulb_coefficient": float(fit.params["hi_wetbulb"]),
            "outcome": outcome, "horizon_hours": horizon,
            "moderator": moderator, "warm_only": warm_only,
            "interpretation": "negative interaction = wind-speed reserve lowers heat-related stress"}


def moderation_analysis(d: pd.DataFrame, train: pd.DataFrame) -> list[dict[str, Any]]:
    """Main moderation plus measurement/outcome/horizon robustness checks."""
    wcols = [c for c in d.columns if c.startswith("wind_speed_ms_")]
    d["wind_speed_median_8station"] = d[wcols].median(axis=1)
    d["wind_speed_mean_8station"] = d[wcols].mean(axis=1)
    d["wind_speed_p10_8station"] = d[wcols].quantile(.10, axis=1)
    d["hi_wetbulb"] = (d["wetbulb_c"] >= train.loc[train["month"].between(5, 9) & train["hour"].between(18, 20), "wetbulb_c"].quantile(.90)).astype(float)
    d["cell"] = d["month"].astype(str) + "_" + d["hour"].astype(str)
    rows: list[dict[str, Any]] = []
    # Main: all warm-season hours, 3-hour stress, median of 8 station wind.
    for outcome in ("stress", "stress_dw", "demand_stress"):
        for mod in ("wind_speed_median_8station", "wind_speed_mean_8station", "wind_speed_p10_8station"):
            for h in (3,) if outcome == "stress" and mod == "wind_speed_median_8station" else (1, 3, 4):
                z = moderation_fit(d, outcome, mod, h, warm_only=True)
                z.update({"analysis": "heat_wind_moderation", "role": "main" if (outcome == "stress" and mod == "wind_speed_median_8station" and h == 3) else "robustness"})
                rows.append(z)
    # Evening-only boundary check for the strict RQ1 window; direction is
    # retained even where sparse event exposure widens the interval.
    d["evening_warm"] = d["month"].between(5, 9) & d["hour"].between(18, 20)
    for h in (1, 3, 4):
        y = f"stress_{h}"
        q = d.loc[d["evening_warm"] & d[y].notna(), ["cell", "hi_wetbulb", "wind_speed_median_8station", y]].dropna().copy()
        q["z_moderator"] = (q["wind_speed_median_8station"] - q["wind_speed_median_8station"].mean()) / q["wind_speed_median_8station"].std(ddof=0)
        q["interaction"] = q["hi_wetbulb"] * q["z_moderator"]
        X = pd.concat([q[["hi_wetbulb", "z_moderator", "interaction"]], pd.get_dummies(q["cell"], drop_first=True, dtype=float)], axis=1)
        X = sm.add_constant(X, has_constant="add")
        fit = sm.OLS(q[y], X).fit(cov_type="HC3"); ci = fit.conf_int().loc["interaction"]
        rows.append({"analysis": "heat_wind_moderation", "role": "evening_boundary",
                     "n": int(len(q)), "n_high_wetbulb": int(q.hi_wetbulb.sum()),
                     "outcome": "stress", "horizon_hours": h,
                     "moderator": "wind_speed_median_8station", "warm_only": False,
                     "interaction_coefficient_mw_per_sd": float(fit.params.interaction),
                     "se_hc3": float(fit.bse.interaction), "ci_low": float(ci.iloc[0]),
                     "ci_high": float(ci.iloc[1]), "p_two_sided": float(fit.pvalues.interaction),
                     "interpretation": "negative interaction = wind-speed reserve lowers heat-related stress"})
    return rows


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    d = add_ramps(prepare(DEFAULT_PANEL))
    dates = sorted(d["date"].dropna().unique())
    cut = dates[int(len(dates) * .60)]
    train = d.loc[d["date"] < cut].copy()
    comp_rows, comp_detail = component_analysis(d, train)
    wind_rows = pooled_wind_equivalence(d, train)
    demand_rows = demand_persistence_refutation(d, train)
    mod_rows = moderation_analysis(d, train)
    pd.DataFrame(comp_rows).to_csv(OUT / "component_contrasts.csv", index=False)
    pd.DataFrame(wind_rows).to_csv(OUT / "wind_equivalence.csv", index=False)
    pd.DataFrame(mod_rows).to_csv(OUT / "moderation_results.csv", index=False)
    result = {
        "panel": str(DEFAULT_PANEL), "n_rows": int(len(d)),
        "time_start": str(d["timestamp_utc"].min()), "time_end": str(d["timestamp_utc"].max()),
        "training_cut_date": str(cut), "training_dates_n": int(len(train["date"].unique())),
        "component_contrasts": comp_detail, "wind_equivalence": wind_rows,
        "demand_persistence_refutation": demand_rows,
        "moderation": mod_rows,
        "a_priori_notes": {
            "wind_equivalence_margin_mw_per_h": 500,
            "wind_margin_rationale": "A 500 MW/h forward-wind difference is a practical sub-1% system-demand change and materially smaller than the 1.5 GW three-hour RQ1 stress contrast.",
            "moderation_exposure": "high wet-bulb indicator uses the frozen training P90; wind speed is the median of eight station fields and is measured at t, before the forward ramp.",
            "causal_scope": "These are observational path/decomposition and moderation estimates; they do not by themselves identify a causal intervention effect.",
        },
    }
    (OUT / "mechanism_results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"component_rows": len(comp_rows), "wind_rows": len(wind_rows), "moderation_rows": len(mod_rows), "out": str(OUT / 'mechanism_results.json')}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
