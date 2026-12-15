#!/usr/bin/env python3
"""Explore pre-specified wet-bulb/wind threshold combinations.

Thresholds are estimated on the first 60% of dates, then event counts and
ramp differences are reported for the full complete-case period and the
held-out test period.  This is descriptive exploration only; it does not
change the frozen WSGRS benchmark or choose a threshold after looking at test
performance.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from repo_paths import EXPLORATORY, output_path

from method_experiment import DEFAULT_PANEL, DEFAULT_OUT, load_and_collapse, split_time


def summarize(frame: pd.DataFrame, wb_q: float, wind_q: float, ref: pd.DataFrame) -> dict[str, object]:
    evening = frame["local_hour"].between(18, 20)
    warm = ref[ref["local_month"].between(5, 9) & ref["local_hour"].between(18, 20)]
    # Fit the wet-bulb threshold on warm/evening observations and wind cutoffs
    # by local month × hour, following the registered Idea definition.
    wb_cut = float(warm["wetbulb_c"].quantile(wb_q)) if len(warm) else float("nan")
    wind_by_hour = ref.groupby(["local_month", "local_hour"])["wind_mw"].quantile(wind_q)
    default_wind = float(ref["wind_mw"].quantile(wind_q))
    keys = pd.MultiIndex.from_frame(frame[["local_month", "local_hour"]])
    wind_cut = pd.Series(keys.map(wind_by_hour), index=frame.index, dtype=float).fillna(default_wind)
    event = evening & frame["wetbulb_c"].ge(wb_cut) & frame["wind_mw"].le(wind_cut)
    y = frame["ramp3_mw"]
    valid = y.notna() & frame["wetbulb_c"].notna() & frame["wind_mw"].notna()
    ev = event & valid
    ne = (~event) & valid
    return {
        "wetbulb_quantile": wb_q,
        "wind_quantile": wind_q,
        "wetbulb_cut_c": wb_cut,
        "wind_cut_default_mw": default_wind,
        "n_valid": int(valid.sum()),
        "event_n": int(ev.sum()),
        "event_share": float(ev.sum() / valid.sum()) if valid.sum() else float("nan"),
        "event_ramp3_mean_mw": float(y[ev].mean()) if ev.any() else float("nan"),
        "nonevent_n": int(ne.sum()),
        "nonevent_ramp3_mean_mw": float(y[ne].mean()) if ne.any() else float("nan"),
        "difference_event_minus_nonevent_mw": float(y[ev].mean() - y[ne].mean()) if ev.any() and ne.any() else float("nan"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", type=Path, default=DEFAULT_PANEL)
    ap.add_argument("--out-dir", type=output_path, default=EXPLORATORY)
    args = ap.parse_args()
    frame = load_and_collapse(args.panel)
    frame = frame.dropna(subset=["ramp3_mw", "wetbulb_c", "wind_mw"]).copy()
    train, _, test = split_time(frame)
    rows: list[dict[str, object]] = []
    for period, part, ref in (("all", frame, train), ("test", test, train)):
        for wb_q in (0.80, 0.85, 0.90, 0.95):
            for wind_q in (0.20, 0.10):
                row = summarize(part, wb_q, wind_q, ref)
                row["period"] = period
                rows.append(row)
    out = {
        "panel": str(args.panel),
        "event_hours_local": "18-20 America/Chicago",
        "threshold_fit_period": {"start": str(train["timestamp_utc"].min()), "end": str(train["timestamp_utc"].max()), "n": int(len(train))},
        "rows": rows,
        "note": "Cutoffs are fit on the training period only; event means are descriptive and do not replace block-bootstrap inference.",
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "threshold_exploration.json").write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    pd.DataFrame(rows).to_csv(args.out_dir / "threshold_exploration.csv", index=False)
    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
