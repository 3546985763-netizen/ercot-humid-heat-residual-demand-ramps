#!/usr/bin/env python3
"""Fast, isolated WSGRS ablation runner.

The full six-model benchmark is intentionally left untouched in
``method_experiment.py``.  This helper reuses its panel construction and
metric code but trains only the five pre-registered WSGRS ablations, writing
``ablation_comparison.json`` so a rerun cannot overwrite the frozen benchmark
result.  ``--max-iter`` provides a documented speed/accuracy knob; the
default (120/140) is sufficient for a screening run and the chosen value is
recorded in the output.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import numpy as np

from repo_paths import output_path

from method_experiment import (
    DEFAULT_PANEL,
    DEFAULT_OUT,
    WSGRS,
    add_features,
    fit_thresholds,
    load_and_collapse,
    metrics,
    split_time,
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", type=Path, default=DEFAULT_PANEL)
    ap.add_argument("--out-dir", type=output_path, default=DEFAULT_OUT)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-iter", type=int, default=120)
    args = ap.parse_args()

    frame = load_and_collapse(args.panel)
    tr0, _, _ = split_time(frame)
    thresholds = fit_thresholds(tr0)
    frame, features = add_features(frame, thresholds)
    frame = frame.dropna(subset=["ramp3_mw"]).copy()
    train, valid, test = split_time(frame)
    ytr = train["ramp3_mw"].to_numpy(float)
    yv = valid["ramp3_mw"].to_numpy(float)
    yt = test["ramp3_mw"].to_numpy(float)
    # Match the frozen six-method benchmark: every ablation uses the
    # intersection of finite target and same-hour previous-week ramp rows.
    common_valid = np.isfinite(yv) & np.isfinite(valid["ramp_lag168"].to_numpy(float))
    common_test = np.isfinite(yt) & np.isfinite(test["ramp_lag168"].to_numpy(float))
    specs = [
        ("WSGRS", features, {}),
        ("WSGRS_no_gate", features, {"gate_mode": "none"}),
        ("WSGRS_no_interaction", [f for f in features if f != "wetbulb_x_lowwind"], {}),
        ("WSGRS_no_residual", features, {"use_residual": False}),
        ("WSGRS_no_lag", [f for f in features if not (f.startswith("R_lag") or f.startswith("ramp_lag"))], {}),
        ("WSGRS_hard_gate", features, {"gate_mode": "hard"}),
    ]
    rows: list[dict[str, object]] = []
    pred_rows: list[pd.DataFrame] = []
    for name, fs, kwargs in specs:
        model = WSGRS(args.seed, **kwargs)
        # Keep the full model's architecture while allowing a fast explicit
        # screening run.  This does not alter the frozen benchmark script.
        model.normal.set_params(max_iter=args.max_iter)
        model.event.set_params(max_iter=max(args.max_iter, int(args.max_iter * 1.15)))
        model.fit(train[fs], ytr)
        pv = model.predict(valid[fs])
        pt = model.predict(test[fs])
        for split_name, yy, pp, part, mask in (("validation", yv, pv, valid, common_valid), ("test", yt, pt, test, common_test)):
            mm = metrics(yy[mask], pp[mask], part.loc[mask, "compound"].to_numpy())
            rows.append({"model": name, "split": split_name, **mm})
        pred_rows.append(pd.DataFrame({
            "timestamp_utc": test.loc[common_test, "timestamp_utc"].astype(str),
            "model": name,
            "y": yt[common_test],
            "prediction": pt[common_test],
            "compound": test.loc[common_test, "compound"].to_numpy(),
        }))

    result = {
        "method": "Weather-State-Gated Residual Stacking (WSGRS)",
        "panel": str(args.panel),
        "thresholds": thresholds,
        "features": features,
        "n_rows": int(len(frame)),
        "common_evaluation_n_test": int(common_test.sum()),
        "max_iter_screening": args.max_iter,
        "metrics": rows,
        "ablation_definitions": {
            "WSGRS_no_gate": "one residual expert fit on all observations; no state gate",
            "WSGRS_no_interaction": "remove wetbulb_x_lowwind cross-product",
            "WSGRS_no_residual": "Ridge load-inertia stage only",
            "WSGRS_no_lag": "remove lagged residual-demand/ramp predictors",
            "WSGRS_hard_gate": "binary compound indicator replaces smooth gate",
        },
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "ablation_comparison.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    pd.concat(pred_rows, ignore_index=True).to_csv(args.out_dir / "ablation_predictions.csv", index=False)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
