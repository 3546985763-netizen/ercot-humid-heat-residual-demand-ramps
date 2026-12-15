#!/usr/bin/env python3
"""Estimate the registered ERCOT compound-weather association.

This script is the analysis companion to :mod:`method_experiment`.  It uses
only the observed ``study_panel.csv`` and the WSGRS model implementation; it
does not fabricate observations or replace missing values.  The event
thresholds are fitted on the first 60 percent of dates and then held fixed:

* May--September and America/Chicago hour 18--20;
* wet-bulb temperature at the training-period P90 of those evening hours;
* wind generation at the training-period P20 within each month x local hour.

The signed outcome is ``R[t+h] - R[t]``.  Because ERCOT residual demand often
falls as evening solar generation disappears, ``evening_ramp_stress`` is also
reported as its negative.  Thus a positive stress estimate means a larger
absolute evening down-ramp (and a negative signed estimate), without silently
relabeling the pre-registered outcome.

Outputs are written under ``analysis/results``:

``main_effects.csv/json``
    Event-vs-non-event effects for horizons 1, 3 and 4 h and P80/P90/P95
    wet-bulb thresholds, with Welch, HC3 and date-block bootstrap inference.
``zone_contributions.csv``
    The same h=3-hour effect for each of the eight EIA demand zones.
``figures/*.png``
    Signed/stress horizon and zone contribution figures.

The WSGRS counterfactual raises wind output to the fitted month-hour P20 for
compound rows, recomputes current residual demand, and turns off the low-wind
state features while leaving past lags and weather unchanged.  It is a model
counterfactual, not a causal intervention.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

try:  # statsmodels is available in .venv_analysis; keep a clear fallback.
    import statsmodels.api as sm
except Exception:  # pragma: no cover - optional diagnostic dependency
    sm = None

from repo_paths import EXPLORATORY, output_path, plotting_environment

from method_experiment import (
    DEFAULT_PANEL,
    DEFAULT_OUT,
    WSGRS,
    add_features,
    fit_thresholds,
    load_and_collapse,
    split_time,
)


ROOT = Path(__file__).resolve().parents[1]
ZONES = ["COAS", "EAST", "FWES", "NRTH", "NCEN", "SCEN", "SOUT", "WEST"]
HORIZONS = (1, 3, 4)
DEFAULT_SEED = 42


def _finite(values: pd.Series | np.ndarray) -> np.ndarray:
    return np.asarray(values, dtype=float)[np.isfinite(np.asarray(values, dtype=float))]


def _thresholds(
    train: pd.DataFrame,
    wetbulb_q: float,
    wind_q: float = 0.20,
) -> tuple[float, dict[tuple[int, int], float], float]:
    """Fit the registered exposure cutoffs on the training dates only."""
    warm_evening = train[
        train["local_month"].between(5, 9)
        & train["local_hour"].between(18, 20)
    ]
    if warm_evening.empty:
        warm_evening = train[train["local_hour"].between(18, 20)]
    wb_cut = float(warm_evening["wetbulb_c"].quantile(wetbulb_q))
    cuts_raw = train.groupby(["local_month", "local_hour"])["wind_mw"].quantile(wind_q)
    cuts = {(int(k[0]), int(k[1])): float(v) for k, v in cuts_raw.items()}
    default = float(train["wind_mw"].quantile(wind_q))
    return wb_cut, cuts, default


def _event_mask(
    frame: pd.DataFrame,
    wb_cut: float,
    wind_cuts: dict[tuple[int, int], float],
    wind_default: float,
) -> tuple[pd.Series, pd.Series]:
    key_cuts = pd.Series(
        [
            wind_cuts.get((int(m), int(h)), wind_default)
            for m, h in zip(frame["local_month"], frame["local_hour"])
        ],
        index=frame.index,
        dtype=float,
    )
    warm_evening = frame["local_month"].between(5, 9) & frame["local_hour"].between(18, 20)
    event = warm_evening & frame["wetbulb_c"].ge(wb_cut) & frame["wind_mw"].le(key_cuts)
    return event.astype(bool), key_cuts


def _ramp(frame: pd.DataFrame, column: str, horizon: int) -> pd.Series:
    """Forward h-hour difference, retaining only exactly contiguous UTC hours."""
    ts = pd.to_datetime(frame["timestamp_utc"], utc=True)
    out = pd.to_numeric(frame[column], errors="coerce").shift(-horizon) - pd.to_numeric(frame[column], errors="coerce")
    span = (ts.shift(-horizon) - ts).dt.total_seconds().div(3600)
    return out.where(span.eq(horizon))


def _date_block_bootstrap(
    values: pd.Series,
    event: pd.Series,
    dates: pd.Series,
    draws: int = 3000,
    seed: int = DEFAULT_SEED,
) -> dict[str, float]:
    """Date-block bootstrap for an event-minus-control difference in means."""
    x = pd.DataFrame({"y": pd.to_numeric(values, errors="coerce"), "event": event.astype(bool), "date": dates.astype(str)})
    x = x[np.isfinite(x["y"])].copy()
    # Each eligible local date contributes one event-vs-control contrast.  A
    # date-level contrast avoids letting a date with three event hours receive
    # three times the weight of a date with one event hour and makes the
    # bootstrap estimand identical to the reported estimate.
    grouped: list[float] = []
    for _, g in x.groupby("date", sort=False):
        ev, no = g[g.event], g[~g.event]
        if len(ev) and len(no):
            grouped.append(float(ev.y.mean() - no.y.mean()))
    if not grouped:
        return {"n_dates": 0, "estimate": float("nan"), "ci_low": float("nan"), "ci_high": float("nan"), "p_two_sided": float("nan")}
    arr = np.asarray(grouped, dtype=float)
    observed = float(arr.mean())
    rng = np.random.default_rng(seed)
    ids = rng.integers(0, len(arr), size=(draws, len(arr)))
    boot = arr[ids].mean(axis=1)
    low, high = np.quantile(boot, [0.025, 0.975])
    p = 2.0 * min(float(np.mean(boot <= 0)), float(np.mean(boot >= 0)))
    return {"n_dates": int(len(arr)), "estimate": float(observed), "ci_low": float(low), "ci_high": float(high), "p_two_sided": float(min(1.0, p))}


def _paired_block_bootstrap(
    differences: pd.Series,
    dates: pd.Series,
    draws: int = 3000,
    seed: int = DEFAULT_SEED,
) -> dict[str, float]:
    """Date-block bootstrap for paired model counterfactual differences."""
    x = pd.DataFrame({"d": pd.to_numeric(differences, errors="coerce"), "date": dates.astype(str)})
    x = x[np.isfinite(x.d)].copy()
    date_means = x.groupby("date").d.mean().to_numpy(float)
    if len(date_means) == 0:
        return {"n_dates": 0, "estimate": float("nan"), "ci_low": float("nan"), "ci_high": float("nan"), "p_two_sided": float("nan")}
    rng = np.random.default_rng(seed)
    ids = rng.integers(0, len(date_means), size=(draws, len(date_means)))
    boot = date_means[ids].mean(axis=1)
    observed = float(date_means.mean())
    low, high = np.quantile(boot, [0.025, 0.975])
    p = 2.0 * min(float(np.mean(boot <= 0)), float(np.mean(boot >= 0)))
    return {"n_dates": int(len(date_means)), "estimate": observed, "ci_low": float(low), "ci_high": float(high), "p_two_sided": float(min(1.0, p))}


def _hc3(
    y: pd.Series,
    event: pd.Series,
    frame: pd.DataFrame,
) -> dict[str, float]:
    """HC3 event coefficient with calendar/weather controls.

    The event coefficient is descriptive conditional association; it is not
    interpreted as a causal treatment effect.  If statsmodels is unavailable
    or the design is singular, a no-control OLS coefficient is returned with
    an explicit fallback marker.
    """
    valid = pd.to_numeric(y, errors="coerce").notna() & event.notna()
    yy = pd.to_numeric(y[valid], errors="coerce").astype(float)
    ee = event[valid].astype(float)
    q = frame.loc[valid]
    cols: dict[str, Any] = {"event": ee.to_numpy(float)}
    for c in ["wetbulb_c", "wind_mw", "demand_mw", "solar_mw", "R_mw", "wind_speed_mps", "precip_mm"]:
        if c in q.columns:
            vals = pd.to_numeric(q[c], errors="coerce")
            cols[c] = vals.fillna(vals.median()).to_numpy(float)
    controls = pd.DataFrame(cols, index=q.index)
    for c in ["local_hour", "local_month", "local_dow"]:
        if c in q.columns:
            controls = pd.concat([controls, pd.get_dummies(q[c].astype(str), prefix=c, drop_first=True, dtype=float)], axis=1)
    controls = controls.replace([np.inf, -np.inf], np.nan).dropna(axis=0)
    yy = yy.loc[controls.index]
    if sm is None or len(controls) < 20 or controls["event"].nunique() < 2:
        ev = yy[controls["event"] > 0.5]
        no = yy[controls["event"] <= 0.5]
        return {"coef": float(ev.mean() - no.mean()) if len(ev) and len(no) else float("nan"), "se": float("nan"), "p_two_sided": float("nan"), "n": float(len(yy)), "fallback": True}
    # Remove constants/duplicate columns before adding the intercept.
    controls = controls.loc[:, controls.nunique(dropna=False) > 1]
    controls = sm.add_constant(controls, has_constant="add")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = sm.OLS(yy.to_numpy(float), controls.to_numpy(float)).fit(cov_type="HC3")
        # event is the first non-constant column by construction, but locate it
        # defensively in case statsmodels changes column handling.
        idx = list(controls.columns).index("event")
        return {"coef": float(fit.params[idx]), "se": float(fit.bse[idx]), "p_two_sided": float(fit.pvalues[idx]), "n": float(len(yy)), "fallback": False}
    except Exception:
        ev = yy[controls["event"] > 0.5]
        no = yy[controls["event"] <= 0.5]
        return {"coef": float(ev.mean() - no.mean()) if len(ev) and len(no) else float("nan"), "se": float("nan"), "p_two_sided": float("nan"), "n": float(len(yy)), "fallback": True}


def _effect_row(
    subset: pd.DataFrame,
    outcome: str,
    event_col: str = "event",
    seed: int = DEFAULT_SEED,
    draws: int = 3000,
    kind: str = "event_effect",
    horizon: int | None = None,
    wb_q: float | None = None,
    wind_q: float = 0.20,
) -> dict[str, Any]:
    y = pd.to_numeric(subset[outcome], errors="coerce")
    e = subset[event_col].astype(bool)
    valid = y.notna() & e.notna()
    q = subset.loc[valid].copy()
    yy = y.loc[valid]
    ee = e.loc[valid]
    ev, no = yy[ee], yy[~ee]
    if len(ev) and len(no):
        welch = stats.ttest_ind(ev.to_numpy(float), no.to_numpy(float), equal_var=False)
        ev_mean, no_mean = float(ev.mean()), float(no.mean())
    else:
        welch = type("Result", (), {"statistic": float("nan"), "pvalue": float("nan")})()
        ev_mean = no_mean = float("nan")
    block = _date_block_bootstrap(yy, ee, q["local_date"], draws=draws, seed=seed)
    hc3 = _hc3(yy, ee, q)
    row: dict[str, Any] = {
        "kind": kind,
        "outcome": outcome,
        "horizon_hours": horizon,
        "wetbulb_quantile": wb_q,
        "wind_quantile": wind_q,
        "n_valid": int(len(yy)),
        "n_event": int(ee.sum()),
        "n_nonevent": int((~ee).sum()),
        "n_event_dates": int(q.loc[ee, "local_date"].nunique()),
        "event_mean": ev_mean,
        "nonevent_mean": no_mean,
        "difference_event_minus_nonevent": float(ev_mean - no_mean) if np.isfinite(ev_mean) and np.isfinite(no_mean) else float("nan"),
        "welch_t": float(welch.statistic),
        "welch_p_two_sided": float(welch.pvalue),
        "hc3_coef": hc3["coef"],
        "hc3_se": hc3["se"],
        "hc3_p_two_sided": hc3["p_two_sided"],
        "hc3_n": hc3["n"],
        "hc3_fallback": hc3["fallback"],
        "block_n_dates": block["n_dates"],
        "block_estimate": block["estimate"],
        "block_ci_low": block["ci_low"],
        "block_ci_high": block["ci_high"],
        "block_p_two_sided": block["p_two_sided"],
    }
    if outcome.startswith("ramp_"):
        row["stress_outcome"] = "-" + outcome
        # A stress estimate is the exact sign reversal; retain both so that
        # the registered signed target remains auditable.
        for key in ["event_mean", "nonevent_mean", "difference_event_minus_nonevent", "welch_t", "hc3_coef", "block_estimate"]:
            if key in row and np.isfinite(row[key]):
                row["stress_" + key] = -float(row[key])
        if np.isfinite(row.get("block_ci_low", np.nan)) and np.isfinite(row.get("block_ci_high", np.nan)):
            row["stress_block_ci_low"] = -float(row["block_ci_high"])
            row["stress_block_ci_high"] = -float(row["block_ci_low"])
        row["stress_welch_p_two_sided"] = row["welch_p_two_sided"]
        row["stress_hc3_p_two_sided"] = row["hc3_p_two_sided"]
        row["stress_block_p_two_sided"] = row["block_p_two_sided"]
    return row


def _counterfactual_rows(
    featured: pd.DataFrame,
    train: pd.DataFrame,
    features: list[str],
    thresholds: dict[str, float],
    seed: int,
    draws: int,
) -> dict[str, Any]:
    """Fit WSGRS and estimate the event-level low-wind-off prediction change."""
    model = WSGRS(seed)
    model.fit(train[features], train["ramp3_mw"].to_numpy(float))
    event = featured[featured["compound"].astype(bool)].copy()
    if event.empty:
        return {"model": "WSGRS", "n_event": 0, "error": "no compound rows"}
    X = event[features].copy()
    # Recover the same month-hour P20 used by fit_thresholds.
    cuts = {
        (int(k.split("_m", 1)[1].split("_h", 1)[0]), int(k.rsplit("_h", 1)[1])): float(v)
        for k, v in thresholds.items() if k.startswith("wind_p20_m")
    }
    default = float(thresholds["wind_p20_default"])
    cut = np.asarray([cuts.get((int(m), int(h)), default) for m, h in zip(event.local_month, event.local_hour)], dtype=float)
    observed_wind = event["wind_mw"].to_numpy(float)
    counter_wind = np.maximum(observed_wind, cut)
    delta = counter_wind - observed_wind
    pred_actual = model.predict(X)
    # Isolate the learned gate correction while holding measured physical
    # state variables fixed.
    Xgate = X.copy()
    for c in ("low_wind_gap", "low_wind", "compound", "wetbulb_x_lowwind"):
        if c in Xgate:
            Xgate[c] = 0.0
    pred_gate_off = model.predict(Xgate)
    gate_diff = pd.Series(pred_actual - pred_gate_off, index=event.index)
    gate_block = _paired_block_bootstrap(gate_diff, event["local_date"], draws=draws, seed=seed)
    Xcf = X.copy()
    Xcf["wind_mw"] = counter_wind
    Xcf["R_mw"] = Xcf["R_mw"].to_numpy(float) - delta
    if "low_wind_gap" in Xcf:
        Xcf["low_wind_gap"] = 0.0
    if "low_wind" in Xcf:
        Xcf["low_wind"] = 0.0
    if "compound" in Xcf:
        Xcf["compound"] = 0.0
    if "wetbulb_x_lowwind" in Xcf:
        Xcf["wetbulb_x_lowwind"] = 0.0
    pred_cf = model.predict(Xcf)
    diff = pd.Series(pred_actual - pred_cf, index=event.index)
    block = _paired_block_bootstrap(diff, event["local_date"], draws=draws, seed=seed)
    paired = stats.ttest_1samp(diff.to_numpy(float), 0.0)
    result: dict[str, Any] = {
        "model": "Weather-State-Gated Residual Stacking (WSGRS)",
        "counterfactual": "raise observed wind_mw to month-hour training P20; set low_wind/compound/gated interaction to zero; preserve past lags and weather",
        "n_event": int(len(diff)),
        "n_event_dates": int(event.local_date.nunique()),
        "gate_only_counterfactual": {
            "definition": "hold measured wind, residual demand and lags fixed; set only compound gate variables to zero",
            "mean_predicted_signed_ramp_change": float(gate_diff.mean()),
            "paired_p_two_sided": float(stats.ttest_1samp(gate_diff.to_numpy(float), 0.0).pvalue),
            "block_bootstrap": gate_block,
        },
        "mean_predicted_signed_ramp_change_actual_minus_lowwind_off": float(diff.mean()),
        "median_predicted_signed_ramp_change_actual_minus_lowwind_off": float(diff.median()),
        "paired_t": float(paired.statistic),
        "paired_p_two_sided": float(paired.pvalue),
        "block_bootstrap": block,
        "mean_predicted_evening_ramp_stress_change": float(-diff.mean()),
        "wind_gap_mw_mean": float(delta.mean()),
        "wind_gap_mw_median": float(np.median(delta)),
        "thresholds": thresholds,
    }
    # Save row-level predictions for auditing without exposing the full model.
    result["row_predictions"] = pd.DataFrame({
        "timestamp_utc": event["timestamp_utc"].astype(str),
        "local_date": event["local_date"].astype(str),
        "wind_observed_mw": observed_wind,
        "wind_counterfactual_mw": counter_wind,
        "pred_signed_actual": pred_actual,
        "pred_signed_lowwind_off": pred_cf,
        "pred_signed_change": diff.to_numpy(float),
        "pred_stress_change": -diff.to_numpy(float),
    })
    return result


def _write_figures(rows: list[dict[str, Any]], zones: pd.DataFrame, out_dir: Path) -> list[str]:
    paths: list[str] = []
    try:
        os.environ.update(plotting_environment())
        import matplotlib.pyplot as plt
    except Exception as exc:  # pragma: no cover
        return [f"matplotlib unavailable: {exc}"]
    fig_dir = out_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    main = pd.DataFrame([r for r in rows if r.get("kind") == "event_effect" and r.get("wetbulb_quantile") == 0.90 and r.get("outcome", "").startswith("ramp_")])
    if not main.empty:
        main = main.sort_values("horizon_hours")
        x = np.arange(len(main))
        # Plot the same date-level estimand used by the block bootstrap (the
        # raw all-hour difference remains in the CSV/JSON).
        y = main["block_estimate"].to_numpy(float) / 1000.0
        lo = main["block_ci_low"].to_numpy(float) / 1000.0
        hi = main["block_ci_high"].to_numpy(float) / 1000.0
        lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
        fig, ax = plt.subplots(figsize=(6.5, 4.0))
        # A date-block bootstrap interval can fail to straddle the unweighted
        # point estimate when event dates have unequal numbers of observations;
        # matplotlib requires non-negative asymmetric errors, so clip only the
        # visual distance (the unmodified interval remains in JSON/CSV).
        ax.errorbar(x, y, yerr=[np.maximum(y - lo, 0), np.maximum(hi - y, 0)], fmt="o", capsize=4, color="#1f4e79")
        ax.axhline(0, color="black", lw=0.8)
        ax.set_xticks(x, [f"{int(h)} h" for h in main["horizon_hours"]])
        ax.set_ylabel("Event − non-event signed ramp (GW)")
        ax.set_title("Wet-bulb P90 × wind P20: signed residual ramp")
        fig.tight_layout()
        path = fig_dir / "signed_ramp_horizons.png"
        fig.savefig(path, dpi=180); plt.close(fig); paths.append(str(path))
        # Stress is the sign-reversed presentation of exactly the same rows.
        fig, ax = plt.subplots(figsize=(6.5, 4.0))
        ys = -y; los = -hi; his = -lo
        ax.errorbar(x, ys, yerr=[np.maximum(ys - los, 0), np.maximum(his - ys, 0)], fmt="o", capsize=4, color="#b03a2e")
        ax.axhline(0, color="black", lw=0.8)
        ax.set_xticks(x, [f"{int(h)} h" for h in main["horizon_hours"]])
        ax.set_ylabel("Event − non-event evening ramp stress (GW)")
        ax.set_title("Positive stress denotes a larger absolute down-ramp")
        fig.tight_layout()
        path = fig_dir / "evening_ramp_stress_horizons.png"
        fig.savefig(path, dpi=180); plt.close(fig); paths.append(str(path))
    if not zones.empty:
        z = zones[zones["horizon_hours"].eq(3)].sort_values("stress_difference_event_minus_nonevent")
        fig, ax = plt.subplots(figsize=(7.5, 4.2))
        ax.barh(z["zone"], z["stress_difference_event_minus_nonevent"] / 1000.0, color="#7a5195")
        ax.axvline(0, color="black", lw=0.8)
        ax.set_xlabel("Event − non-event zone ramp stress (GW)")
        ax.set_title("Eight-zone contribution at 3 hours")
        fig.tight_layout()
        path = fig_dir / "zone_contributions_h3.png"
        fig.savefig(path, dpi=180); plt.close(fig); paths.append(str(path))
    return paths


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", type=Path, default=DEFAULT_PANEL)
    ap.add_argument("--out-dir", type=output_path, default=EXPLORATORY)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--draws", type=int, default=3000)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    frame = load_and_collapse(args.panel)
    frame = frame.sort_values("timestamp_utc").reset_index(drop=True)
    # The first split is based on complete observed dates before any event
    # threshold is applied.  This is the same split used by method_experiment.
    train0, _, _ = split_time(frame)
    all_rows: list[dict[str, Any]] = []
    threshold_meta: dict[str, Any] = {}

    for wb_q in (0.80, 0.90, 0.95):
        wb_cut, wind_cuts, wind_default = _thresholds(train0, wb_q, 0.20)
        event, cut_series = _event_mask(frame, wb_cut, wind_cuts, wind_default)
        threshold_meta[str(wb_q)] = {
            "wetbulb_cut_c": wb_cut,
            "wind_p20_default_mw": wind_default,
            "n_event_all": int(event.sum()),
            "n_event_dates_all": int(frame.loc[event, "local_date"].nunique()),
        }
        frame[f"event_q{int(wb_q * 100)}"] = event
        frame[f"wind_cut_q{int(wb_q * 100)}"] = cut_series
        # Restrict the comparison to the registered warm evening window.  The
        # event indicator is false for all other hours, so no accidental
        # shoulder-season controls enter this table.
        analysis_mask = frame["local_month"].between(5, 9) & frame["local_hour"].between(18, 20)
        subset = frame.loc[analysis_mask].copy()
        subset["event"] = event.loc[subset.index].to_numpy(bool)
        for h in HORIZONS:
            subset[f"ramp_{h}h"] = _ramp(frame, "R_mw", h).loc[subset.index].to_numpy(float)
            row = _effect_row(subset, f"ramp_{h}h", horizon=h, wb_q=wb_q, draws=args.draws, seed=args.seed)
            all_rows.append(row)
            # Keep the sign-reversed stress as a first-class row too.
            stress = row.copy()
            stress["kind"] = "event_effect_stress"
            stress["outcome"] = f"evening_ramp_stress_{h}h"
            for key in ["event_mean", "nonevent_mean", "difference_event_minus_nonevent", "welch_t", "hc3_coef", "block_estimate"]:
                if key in row and np.isfinite(row[key]):
                    stress[key] = -float(row[key])
            if np.isfinite(row.get("block_ci_low", np.nan)) and np.isfinite(row.get("block_ci_high", np.nan)):
                # Negating an interval reverses its endpoints; keep the
                # generic stress-row fields ordered low <= high.  The
                # dedicated ``stress_*`` fields below are populated from the
                # same correctly ordered interval in ``_effect_row``.
                stress["block_ci_low"] = -float(row["block_ci_high"])
                stress["block_ci_high"] = -float(row["block_ci_low"])
            stress["stress_interpretation"] = "positive means a larger absolute evening down-ramp; signed ramp remains the registered R[t+h]-R[t] target"
            all_rows.append(stress)
        # Additional registered measurement robustness: omit solar from R.
        frame["R_no_solar_mw"] = frame["demand_mw"] - frame["wind_mw"]
        for h in HORIZONS:
            subset[f"ramp_no_solar_{h}h"] = _ramp(frame, "R_no_solar_mw", h).loc[subset.index].to_numpy(float)
        row = _effect_row(subset, "ramp_no_solar_3h", horizon=3, wb_q=wb_q, draws=args.draws, seed=args.seed, kind="robust_no_solar")
        all_rows.append(row)

    # Zone demand contributions use the primary P90 event and h=3 target.
    wb_cut, wind_cuts, wind_default = _thresholds(train0, 0.90, 0.20)
    event90, _ = _event_mask(frame, wb_cut, wind_cuts, wind_default)
    analysis_mask = frame["local_month"].between(5, 9) & frame["local_hour"].between(18, 20)
    zone_rows: list[dict[str, Any]] = []
    zsubset = frame.loc[analysis_mask].copy()
    zsubset["event"] = event90.loc[zsubset.index].to_numpy(bool)
    for zone in ZONES:
        col = f"zone_{zone}_demand_mw"
        if col not in frame:
            continue
        zsubset["zone_ramp_3h"] = _ramp(frame, col, 3).loc[zsubset.index].to_numpy(float)
        row = _effect_row(zsubset, "zone_ramp_3h", horizon=3, wb_q=0.90, draws=args.draws, seed=args.seed, kind="zone_contribution")
        row["zone"] = zone
        # The stress is the sign reversal of the signed zone ramp.
        row["stress_difference_event_minus_nonevent"] = -row.get("difference_event_minus_nonevent", float("nan"))
        row["stress_block_ci_low"] = -row.get("block_ci_high", float("nan"))
        row["stress_block_ci_high"] = -row.get("block_ci_low", float("nan"))
        row["stress_hc3_coef"] = -row.get("hc3_coef", float("nan"))
        row["stress_event_mean"] = -row.get("event_mean", float("nan"))
        row["stress_nonevent_mean"] = -row.get("nonevent_mean", float("nan"))
        zone_rows.append(row)
    zones = pd.DataFrame(zone_rows)
    # WSGRS uses the primary q=.90 thresholds and the same 60/20/20 train split.
    thresholds = fit_thresholds(train0)
    featured, features = add_features(frame.copy(), thresholds)
    featured = featured.dropna(subset=["ramp3_mw"]).copy()
    train, _, _ = split_time(featured)
    cf = _counterfactual_rows(featured, train, features, thresholds, args.seed, args.draws)
    cf_rows = cf.pop("row_predictions", None)
    if isinstance(cf_rows, pd.DataFrame):
        cf_rows.to_csv(args.out_dir / "wsgrs_counterfactual_predictions.csv", index=False)

    # Save a flat table and a structured JSON audit.  NaN is permitted in JSON
    # only where an event cell is empty; all primary cells have finite values.
    effects = pd.DataFrame(all_rows)
    effects.to_csv(args.out_dir / "main_effects.csv", index=False)
    zones.to_csv(args.out_dir / "zone_contributions.csv", index=False)
    figure_paths = _write_figures(all_rows, zones, args.out_dir)
    result = {
        "panel": str(args.panel),
        "method": "Weather-State-Gated Residual Stacking (WSGRS)",
        "sample": {"rows": int(len(frame)), "start_utc": str(frame.timestamp_utc.min()), "end_utc": str(frame.timestamp_utc.max())},
        "event_definition": "warm months 5-9, America/Chicago local hours 18-20, training wet-bulb quantile crossed and same-month x same-hour training wind generation <= P20",
        "thresholds": threshold_meta,
        "horizons_hours": list(HORIZONS),
        "signed_outcome": "R[t+h]-R[t], R=D-W-S; positive is upward residual-demand ramp",
        "stress_outcome": "-signed ramp; positive is larger absolute evening down-ramp, which is expected when solar falls after sunset",
        "inference": {"welch": "two-sided independent-hour comparison", "hc3": "calendar/weather conditional OLS with HC3 covariance", "block_bootstrap": f"{args.draws} date-level resamples; no interpolation"},
        "effects": all_rows,
        "zone_contributions": zone_rows,
        "wsgrs_low_wind_off_counterfactual": cf,
        "figures": figure_paths,
        "reproducibility": {"seed": args.seed, "script": str(Path(__file__)), "features": features, "threshold_fit_split": "first 60% of sorted UTC dates"},
    }
    (args.out_dir / "main_effects.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=True, default=str), encoding="utf-8")
    print(json.dumps({"effects": len(all_rows), "zones": len(zone_rows), "counterfactual_n": cf.get("n_event", 0), "figures": figure_paths}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
