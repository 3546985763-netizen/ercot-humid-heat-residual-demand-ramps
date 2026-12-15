#!/usr/bin/env python3
"""Reproduce the WSGRS low-wind counterfactual on held-out observations.

This is kept separate from the benchmark writer so the counterfactual and its
uncertainty can be audited independently.  WSGRS is fitted only on the
training dates; predictions are then evaluated for train/validation/test/all
periods for transparency.  The test-period line is the out-of-time estimate.
The counterfactual removes the low-wind state features while holding all other
observed weather, calendar and lag features fixed.  It is an associational
model contrast, not a causal intervention.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np
import pandas as pd

from method_experiment import WSGRS, add_features, fit_thresholds, load_and_collapse, split_time


from repo_paths import EXPLORATORY, PANEL
OUT_CSV = EXPLORATORY / "independent_validation_counterfactual.csv"
OUT_JSON = EXPLORATORY / "independent_validation_counterfactual.json"


def summarize(values: np.ndarray, dates: np.ndarray, draws: int = 5000) -> dict[str, object]:
    """Date-block bootstrap and sign permutation for event-date effects."""
    values = np.asarray(values, dtype=float)
    dates = np.asarray(dates).astype(str)
    groups = pd.DataFrame({"date": dates, "effect": values}).groupby("date")["effect"].mean()
    date_values = groups.to_numpy(dtype=float)
    if len(date_values) == 0:
        return {"event_hours": 0, "event_dates": 0, "mean_effect_mw": float("nan"), "ci95_low_mw": float("nan"), "ci95_high_mw": float("nan"), "p_bootstrap_nonpositive": float("nan"), "p_sign_permutation": float("nan")}
    rng = np.random.default_rng(42)
    boot = np.asarray([rng.choice(date_values, len(date_values), replace=True).mean() for _ in range(draws)])
    signs = rng.choice(np.array([-1.0, 1.0]), size=(draws, len(date_values)), replace=True)
    perm = (signs * date_values).mean(axis=1)
    observed = float(date_values.mean())
    return {
        "event_hours": int(len(values)),
        "event_dates": int(len(date_values)),
        "mean_effect_mw": observed,
        "date_effects_mw": {str(k): float(v) for k, v in groups.items()},
        "ci95_low_mw": float(np.quantile(boot, 0.025)),
        "ci95_high_mw": float(np.quantile(boot, 0.975)),
        "p_bootstrap_nonpositive": float(np.mean(boot <= 0)),
        "p_sign_permutation": float((np.sum(np.abs(perm) >= abs(observed)) + 1) / (draws + 1)),
    }


def main() -> int:
    frame = load_and_collapse(PANEL)
    train0, valid0, test0 = split_time(frame)
    thresholds = fit_thresholds(train0)
    frame, features = add_features(frame, thresholds)
    frame = frame.dropna(subset=["ramp3_mw"]).copy()
    train, valid, test = split_time(frame)
    model = WSGRS(42)
    model.fit(train[features], train["ramp3_mw"].to_numpy(float))

    rows: list[pd.DataFrame] = []
    for period, part in (("train", train), ("validation", valid), ("test", test), ("all", frame)):
        x = part[features].copy()
        observed_prediction = model.predict(x)
        counterfactual = x.copy()
        for col in ("low_wind_gap", "wetbulb_x_lowwind", "low_wind", "compound"):
            if col in counterfactual:
                counterfactual[col] = 0.0
        no_low_wind_prediction = model.predict(counterfactual)
        local_date = part["timestamp_utc"].dt.tz_convert("America/Chicago").dt.date.astype(str).to_numpy()
        event = part["compound"].to_numpy(dtype=float) > 0.5
        # Positive means the fitted model predicts a larger upward residual ramp
        # under the observed low-wind state than under its no-low-wind contrast.
        effects = observed_prediction - no_low_wind_prediction
        rows.append(pd.DataFrame({
            "period": period,
            "timestamp_utc": part["timestamp_utc"].astype(str).to_numpy(),
            "local_date": local_date,
            "compound": event.astype(int),
            "prediction_observed": observed_prediction,
            "prediction_no_low_wind": no_low_wind_prediction,
            "effect_mw": effects,
        }))

    detail = pd.concat(rows, ignore_index=True)
    summaries: dict[str, object] = {}
    for period in ("train", "validation", "test", "all"):
        part = detail[(detail["period"] == period) & (detail["compound"] == 1)]
        summaries[period] = summarize(part["effect_mw"].to_numpy(), part["local_date"].to_numpy())
    result = {
        "panel": str(PANEL),
        "method": "WSGRS fitted on train dates; low_wind_gap, wetbulb_x_lowwind, low_wind and compound set to zero for contrast",
        "thresholds": thresholds,
        "test_start": str(test["timestamp_utc"].min()),
        "test_end": str(test["timestamp_utc"].max()),
        "periods": summaries,
        "bootstrap_draws": 5000,
        "pass_rule": "directional support requires positive effect and 95% date-block CI above zero; test has few event dates and is reported as directional rather than causal significance",
        "pass_directional_test": bool(summaries["test"]["mean_effect_mw"] > 0 and summaries["test"]["ci95_low_mw"] > 0),
        "caveat": "The model contrast is associational and the held-out test contains only a small number of compound event dates; full-period inference includes in-sample predictions and is not a substitute for the temporal audit.",
    }
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    detail.to_csv(OUT_CSV, index=False)
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=True, default=str), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=True, default=str))
    return 0 if result["pass_directional_test"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
