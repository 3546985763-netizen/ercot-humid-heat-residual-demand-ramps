#!/usr/bin/env python3
"""Audit six-method comparisons on a common finite prediction sample.

``SeasonalNaive`` can lose a few rows when a prior-week ramp is unavailable
after an isolated gap.  The frozen benchmark reports each model's native
valid count; this read-only audit additionally restricts every model to the
intersection of timestamps with finite predictions, making the ranking
strictly comparable without changing the benchmark files.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from repo_paths import ARCHIVED, REPRODUCED, output_path
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--predictions", type=Path, default=ARCHIVED / "method" / "method_predictions.csv"); ap.add_argument("--out", type=output_path, default=REPRODUCED / "audit" / "common_sample_audit.json"); args = ap.parse_args()
    p = pd.read_csv(args.predictions)
    p["prediction"] = pd.to_numeric(p["prediction"], errors="coerce"); p["y"] = pd.to_numeric(p["y"], errors="coerce")
    models = sorted(p["model"].dropna().unique()); finite_sets = []
    for m in models:
        q = p[(p.model == m) & np.isfinite(p.prediction) & np.isfinite(p.y)]
        finite_sets.append(set(q.timestamp_utc.astype(str)))
    common = set.intersection(*finite_sets) if finite_sets else set()
    rows=[]
    for m in models:
        q=p[(p.model==m)&p.timestamp_utc.astype(str).isin(common)].copy(); y=q.y.to_numpy(float); pred=q.prediction.to_numpy(float)
        rows.append({"model":m,"n":int(len(q)),"MAE":float(mean_absolute_error(y,pred)),"RMSE":float(math.sqrt(mean_squared_error(y,pred))),"R2":float(r2_score(y,pred))})
    out={"predictions":str(args.predictions),"n_common_timestamps":int(len(common)),"models":models,"metrics":rows,"rule":"intersection of finite y/prediction timestamps across every model; no refitting"}
    args.out.parent.mkdir(parents=True,exist_ok=True); args.out.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8"); print(json.dumps(out,ensure_ascii=False,indent=2)); return 0

if __name__ == "__main__": raise SystemExit(main())
