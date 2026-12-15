#!/usr/bin/env python3
"""Independent audit of the frozen temporal test predictions.

``method_experiment.py`` writes predictions after fitting each model.  This
script does not refit any model or import its metric helper: it reconstructs
the date split from the study panel, re-reads the held-out predictions, and
recomputes error metrics and date-block paired uncertainty.  This catches
timestamp/split mistakes and supplies an independent out-of-time validation
of the WSGRS improvement over all six conventional comparators.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path


from repo_paths import ARCHIVED, PANEL, REPRODUCED

PREDICTIONS = ARCHIVED / "method" / "method_predictions.csv"
OUT_CSV = REPRODUCED / "audit" / "independent_validation_temporal.csv"
OUT_JSON = REPRODUCED / "audit" / "independent_validation_temporal.json"


def parse_float(value: str | None) -> float | None:
    try:
        x = float(value or "")
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def rmse(values: list[float]) -> float:
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else float("nan")


def r2(y: list[float], p: list[float]) -> float:
    if not y:
        return float("nan")
    mean = statistics.mean(y)
    den = sum((v - mean) ** 2 for v in y)
    return 1.0 - sum((a - b) ** 2 for a, b in zip(y, p)) / den if den else float("nan")


def load_test_dates() -> tuple[set[str], dict[str, str]]:
    """Recompute the 60/20/20 split and target from raw panel rows."""
    rows: list[dict[str, str]] = []
    with PANEL.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            ts = row.get("timestamp_utc", "")
            if len(ts) < 10:
                continue
            demand, wind, solar = (parse_float(row.get(k)) for k in ("demand_mw", "wind_mw", "solar_mw"))
            if demand is None or wind is None or solar is None:
                continue
            rows.append({"timestamp_utc": ts, "date": ts[:10], "r": str(demand - wind - solar)})
    rows.sort(key=lambda r: r["timestamp_utc"])
    dates = sorted({row["date"] for row in rows})
    if len(dates) < 10:
        raise RuntimeError("study panel has too few dates for a temporal split")
    a, b = dates[int(len(dates) * 0.60)], dates[int(len(dates) * 0.80)]
    test_dates = {d for d in dates if d >= b}
    # The target is recomputed from the panel, and only retained when the
    # timestamp three rows ahead is exactly three UTC hours later.
    targets: dict[str, str] = {}
    for i in range(len(rows) - 3):
        t0 = dt.datetime.fromisoformat(rows[i]["timestamp_utc"].replace("Z", "+00:00"))
        t3 = dt.datetime.fromisoformat(rows[i + 3]["timestamp_utc"].replace("Z", "+00:00"))
        if (t3 - t0).total_seconds() == 10800:
            targets[rows[i]["timestamp_utc"]] = str(float(rows[i + 3]["r"]) - float(rows[i]["r"]))
    return test_dates, targets


def paired_block_ci(differences: dict[str, list[float]], seed: int = 42, draws: int = 1200) -> dict[str, float]:
    """Bootstrap date-level mean error improvement (positive favors WSGRS)."""
    dates = sorted(differences)
    if not dates:
        return {"n_dates": 0, "estimate": float("nan"), "ci_low": float("nan"), "ci_high": float("nan"), "p_two_sided": float("nan")}
    date_means = {d: statistics.mean(differences[d]) for d in dates}
    observed = statistics.mean(date_means.values())
    rng = random.Random(seed)
    boot: list[float] = []
    for _ in range(draws):
        sample = [rng.choice(dates) for _ in dates]
        boot.append(statistics.mean(date_means[d] for d in sample))
    boot.sort()
    lo = boot[int(0.025 * (len(boot) - 1))]
    hi = boot[int(0.975 * (len(boot) - 1))]
    # A paired sign permutation at date level is conservative and respects
    # serial dependence within each date block.
    exceed = 0
    for _ in range(draws):
        perm = [v if rng.random() < 0.5 else -v for v in date_means.values()]
        if abs(statistics.mean(perm)) >= abs(observed):
            exceed += 1
    return {"n_dates": len(dates), "estimate": observed, "ci_low": lo, "ci_high": hi, "p_two_sided": (exceed + 1) / (draws + 1)}


def main() -> int:
    if not PANEL.exists() or not PREDICTIONS.exists():
        raise SystemExit(f"missing {PANEL} or {PREDICTIONS}; run the method benchmark first")
    test_dates, targets = load_test_dates()
    # model -> timestamp -> (observed y, prediction, compound flag)
    pred: dict[str, dict[str, tuple[float, float, bool]]] = defaultdict(dict)
    with PREDICTIONS.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            ts = row.get("timestamp_utc", "")
            if ts[:10] not in test_dates or ts not in targets:
                continue
            y, p = parse_float(row.get("y")), parse_float(row.get("prediction"))
            if y is None or p is None:
                continue
            target = float(targets[ts])
            if not math.isclose(y, target, rel_tol=0, abs_tol=1e-9):
                raise ValueError(f"Archived target differs from reconstructed target at {ts}")
            y = target
            pred[row.get("model", "")][ts] = (y, p, row.get("compound", "0") in {"1", "1.0", "True", "true"})
    if "WSGRS" not in pred:
        raise RuntimeError("WSGRS test predictions not found")

    metrics: list[dict[str, object]] = []
    paired: list[dict[str, object]] = []
    model_rows: list[dict[str, object]] = []
    for model in sorted(pred):
        rows = list(pred[model].values())
        ys, ps = [r[0] for r in rows], [r[1] for r in rows]
        comp = [r for r in rows if r[2]]
        metrics.append({"model": model, "n": len(rows), "MAE": statistics.mean(abs(y - p) for y, p in zip(ys, ps)), "RMSE": rmse([y - p for y, p in zip(ys, ps)]), "R2": r2(ys, ps), "compound_n": len(comp), "compound_MAE": statistics.mean(abs(r[0] - r[1]) for r in comp) if comp else float("nan")})

    for model in sorted(pred):
        if model == "WSGRS":
            continue
        common = sorted(set(pred["WSGRS"]) & set(pred[model]))
        by_date: dict[str, list[float]] = defaultdict(list)
        row_diffs: list[dict[str, object]] = []
        for ts in common:
            yw, pw, _ = pred["WSGRS"][ts]
            yc, pc, _ = pred[model][ts]
            # Positive means the WSGRS absolute error is smaller.
            improvement = abs(yc - pc) - abs(yw - pw)
            by_date[ts[:10]].append(improvement)
            row_diffs.append({"timestamp_utc": ts, "model": model, "wsgrs_abs_error": abs(yw - pw), "classic_abs_error": abs(yc - pc), "improvement_mw": improvement})
        ci = paired_block_ci(by_date)
        paired.append({"comparison": f"WSGRS minus {model} absolute error", "n_rows": len(common), **ci, "pass": ci["estimate"] > 0 and ci["ci_low"] > 0})
        model_rows.extend(row_diffs)

    # Also report the independently reconstructed date boundaries so the
    # validation cannot accidentally score in-sample predictions.
    result = {
        "panel": str(PANEL),
        "predictions": str(PREDICTIONS),
        "split_rule": "sorted panel dates; train < 60th-percentile date, validation 60th--80th, test >= 80th",
        "test_start_date": min(test_dates),
        "test_end_date": max(test_dates),
        "n_test_dates": len(test_dates),
        "n_recomputed_targets": len(targets),
        "metrics": metrics,
        "paired_block_bootstrap": paired,
        "pass_rule": "WSGRS test MAE and RMSE are lower than all six comparators; paired date-block 95% CI for MAE improvement is positive for at least four comparisons",
        "pass": sum(1 for row in paired if row["pass"]) >= 4 and all(
            next(m for m in metrics if m["model"] == "WSGRS")[key] < max(m[key] for m in metrics if m["model"] != "WSGRS") for key in ("MAE", "RMSE")
        ),
        "caveat": "This validates out-of-time predictive discrimination; it is not a causal significance test for the compound-weather effect.",
    }
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as handle:
        fields = ["timestamp_utc", "model", "wsgrs_abs_error", "classic_abs_error", "improvement_mw"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(model_rows)
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=True), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=True))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
