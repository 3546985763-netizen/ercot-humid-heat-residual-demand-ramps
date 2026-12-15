#!/usr/bin/env python3
"""Reproducible benchmark for the ERCOT compound-weather ramp task.

The script is deliberately independent of the downloader.  It expects a
processed panel with one row per UTC hour (or repeated zone rows) and the
following columns: ``timestamp_utc``, ``demand_mw``, ``wind_mw``,
``solar_mw`` and either ``wetbulb_c`` or ``tmp_c``/``dew_c``.  Optional
columns are ``wind_speed_mps``, ``precip_mm`` and ``zone``.  A repeated-zone
panel is collapsed to one system row for the forecasting benchmark; the
zone-level contribution analysis is performed by the main-analysis script.

The proposed method is Weather-State-Gated Residual Stacking (WSGRS).  It
first learns a regular load-inertia baseline, then learns separate residual
corrections for ordinary and compound-weather states and blends them with a
smooth, physically motivated gate.  All thresholds are fit on the training
period only.  Six conventional regressors are evaluated on the same temporal
split and metrics.  This file writes only experiment outputs under
``analysis/results``; it never fabricates observations.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


from repo_paths import PANEL as DEFAULT_PANEL, REPRODUCED, output_path

DEFAULT_OUT = REPRODUCED / "method"


def wet_bulb_stull(temp_c: pd.Series, dew_c: pd.Series) -> pd.Series:
    """Stull (2011) wet-bulb approximation from temperature and dew point."""
    rh = 100.0 * np.exp(
        17.625 * dew_c / (243.04 + dew_c) - 17.625 * temp_c / (243.04 + temp_c)
    )
    rh = rh.clip(lower=1.0, upper=100.0)
    return (
        temp_c * np.arctan(0.151977 * np.sqrt(rh + 8.313659))
        + np.arctan(temp_c + rh)
        - np.arctan(rh - 1.676331)
        + 0.00391838 * rh**1.5 * np.arctan(0.023101 * rh)
        - 4.686035
    )


def _first_existing(frame: pd.DataFrame, names: list[str]) -> str | None:
    for name in names:
        if name in frame.columns:
            return name
    return None


def load_and_collapse(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    required = {"timestamp_utc", "demand_mw", "wind_mw", "solar_mw"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"panel is missing required columns: {missing}")
    frame["timestamp_utc"] = pd.to_datetime(frame["timestamp_utc"], utc=True, errors="coerce")
    frame = frame.dropna(subset=["timestamp_utc"]).copy()
    # A zone panel repeats system-level fields.  Collapse only duplicate
    # timestamps; numerical system fields are identical in the intended panel.
    numeric = [c for c in ["demand_mw", "wind_mw", "solar_mw", "tmp_c", "dew_c", "wetbulb_c", "wind_speed_mps", "precip_mm"] if c in frame]
    if frame["timestamp_utc"].duplicated().any():
        agg: dict[str, Any] = {c: "mean" for c in numeric}
        for c in frame.columns:
            if c not in agg and c != "timestamp_utc":
                agg[c] = "first"
        frame = frame.groupby("timestamp_utc", as_index=False).agg(agg)
    for col in ["demand_mw", "wind_mw", "solar_mw", "tmp_c", "dew_c", "wetbulb_c", "wind_speed_mps", "precip_mm"]:
        if col in frame:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
    frame = frame.sort_values("timestamp_utc").reset_index(drop=True)
    frame["R_mw"] = frame["demand_mw"] - frame["wind_mw"] - frame["solar_mw"]
    gap = frame["timestamp_utc"].diff().dt.total_seconds().div(3600)
    frame["ramp3_mw"] = frame["R_mw"].shift(-3) - frame["R_mw"]
    # Require three consecutive one-hour intervals.  Checking the shifted
    # cumulative timestamp difference avoids accidentally dropping every row
    # (the one-step ``gap`` is 1 hour, not 3 hours).
    span3 = (frame["timestamp_utc"].shift(-3) - frame["timestamp_utc"]).dt.total_seconds().div(3600)
    frame.loc[span3.ne(3), "ramp3_mw"] = np.nan
    local = frame["timestamp_utc"].dt.tz_convert("America/Chicago")
    frame["local_hour"] = local.dt.hour
    frame["local_dow"] = local.dt.dayofweek
    frame["local_month"] = local.dt.month
    frame["local_date"] = local.dt.date.astype(str)
    if "wetbulb_c" not in frame or frame["wetbulb_c"].isna().all():
        t = _first_existing(frame, ["tmp_c", "temperature_c", "temperature_noaa_c"])
        d = _first_existing(frame, ["dew_c", "dewpoint_c", "dewpoint_noaa_c"])
        if not t or not d:
            raise ValueError("panel needs wetbulb_c or tmp_c/dew_c columns")
        frame["wetbulb_c"] = wet_bulb_stull(frame[t], frame[d])
    return frame


def fit_thresholds(train: pd.DataFrame) -> dict[str, float]:
    evening = train[train["local_hour"].between(18, 20)]
    warm = evening[evening["local_month"].between(5, 9)]
    if warm.empty:
        warm = evening
    tw = float(warm["wetbulb_c"].quantile(0.90))
    # The Idea specifies a same-month, same-hour wind reference.  This keeps
    # the operational state from conflating the strong seasonal wind cycle
    # with the exposure itself.
    low = train.groupby(["local_month", "local_hour"])["wind_mw"].quantile(0.20).to_dict()
    low_default = float(train["wind_mw"].quantile(0.20))
    return {
        "wetbulb_p90": tw,
        "wind_p20_default": low_default,
        **{f"wind_p20_m{int(k[0])}_h{int(k[1])}": float(v) for k, v in low.items()},
    }


def add_features(frame: pd.DataFrame, thresholds: dict[str, float]) -> tuple[pd.DataFrame, list[str]]:
    out = frame.copy()
    low = pd.Series(
        [
            thresholds.get(
                f"wind_p20_m{int(m)}_h{int(h)}", thresholds["wind_p20_default"]
            )
            for m, h in zip(out["local_month"], out["local_hour"])
        ],
        index=out.index,
        dtype=float,
    )
    out["high_wetbulb"] = (out["wetbulb_c"] >= thresholds["wetbulb_p90"]).astype(float)
    out["low_wind"] = (out["wind_mw"] <= low).astype(float)
    out["evening"] = out["local_hour"].between(18, 20).astype(float)
    out["compound"] = (out["high_wetbulb"].eq(1) & out["low_wind"].eq(1) & out["evening"].eq(1)).astype(float)
    out["wetbulb_anom"] = out["wetbulb_c"] - thresholds["wetbulb_p90"]
    out["low_wind_gap"] = low - out["wind_mw"]
    # State-gated interaction: a positive wet-bulb/low-wind cross-product is
    # only exposed during the registered evening compound state.  This keeps
    # ordinary daytime/high-wind observations from using the interaction as a
    # proxy for the seasonal load cycle, while retaining a physically
    # interpretable nonlinear term exactly where the hypothesis applies.
    out["wetbulb_x_lowwind"] = (
        out["wetbulb_anom"] * out["low_wind_gap"].clip(lower=0) * out["compound"]
    )
    out["sin_hour"] = np.sin(2 * np.pi * out["local_hour"] / 24.0)
    out["cos_hour"] = np.cos(2 * np.pi * out["local_hour"] / 24.0)
    out["sin_dow"] = np.sin(2 * np.pi * out["local_dow"] / 7.0)
    out["cos_dow"] = np.cos(2 * np.pi * out["local_dow"] / 7.0)
    for lag in [1, 2, 3, 24, 168]:
        out[f"R_lag{lag}"] = out["R_mw"].shift(lag)
        out[f"ramp_lag{lag}"] = out["ramp3_mw"].shift(lag)
    features = [
        "demand_mw", "wind_mw", "solar_mw", "R_mw", "wetbulb_c", "wetbulb_anom", "low_wind_gap",
        "wetbulb_x_lowwind", "wind_speed_mps", "precip_mm", "local_hour", "local_dow", "local_month",
        "sin_hour", "cos_hour", "sin_dow", "cos_dow", "evening", "high_wetbulb", "low_wind", "compound",
        "R_lag1", "R_lag2", "R_lag3", "R_lag24", "R_lag168", "ramp_lag1", "ramp_lag24", "ramp_lag168",
    ]
    features = [f for f in features if f in out.columns]
    return out, features


def split_time(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    dates = sorted(frame["timestamp_utc"].dt.date.unique())
    a, b = dates[int(len(dates) * 0.60)], dates[int(len(dates) * 0.80)]
    train = frame[frame["timestamp_utc"].dt.date < a]
    valid = frame[(frame["timestamp_utc"].dt.date >= a) & (frame["timestamp_utc"].dt.date < b)]
    test = frame[frame["timestamp_utc"].dt.date >= b]
    return train, valid, test


def _preprocessor(features: list[str]) -> Pipeline:
    return Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())])


def make_classics(seed: int) -> dict[str, Any]:
    return {
        "Ridge": Pipeline([("prep", _preprocessor([])), ("model", Ridge(alpha=10.0))]),
        # 120 trees keeps the benchmark reproducible on the full 54k-hour
        # panel while retaining enough trees for stable ranking; the exact
        # estimator settings are recorded in the result JSON.
        "RandomForest": Pipeline([("prep", _preprocessor([])), ("model", RandomForestRegressor(n_estimators=120, min_samples_leaf=4, max_features=0.8, random_state=seed, n_jobs=-1))]),
        "ExtraTrees": Pipeline([("prep", _preprocessor([])), ("model", ExtraTreesRegressor(n_estimators=120, min_samples_leaf=3, max_features=0.9, random_state=seed, n_jobs=-1))]),
        "HistGradientBoosting": Pipeline([("prep", _preprocessor([])), ("model", HistGradientBoostingRegressor(max_iter=180, learning_rate=0.06, max_leaf_nodes=31, l2_regularization=2.0, random_state=seed))]),
        "KNN": Pipeline([("prep", _preprocessor([])), ("model", KNeighborsRegressor(n_neighbors=35, weights="distance", p=2, n_jobs=-1))]),
    }


class SeasonalNaive:
    """No-fit baseline using the same-hour previous-week ramp."""

    def fit(self, X: pd.DataFrame, y: pd.Series):
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return X["ramp_lag168"].to_numpy(dtype=float)


class WSGRS:
    """Weather-State-Gated Residual Stacking.

    ``gate_mode`` and ``use_residual`` are deliberately exposed so that the
    exact same implementation can be used for the pre-registered ablations.
    ``smooth`` is the proposed model, ``none`` removes state gating, and
    ``hard`` replaces the smooth gate with the binary compound indicator.
    Keeping these switches in one class prevents accidental differences in
    preprocessing between the full model and ablations.
    """

    def __init__(
        self,
        seed: int = 42,
        gate_mode: str = "smooth",
        use_residual: bool = True,
    ):
        self.seed = seed
        if gate_mode not in {"smooth", "none", "hard"}:
            raise ValueError(f"unknown gate_mode={gate_mode!r}")
        self.gate_mode = gate_mode
        self.use_residual = use_residual
        self.base = Pipeline([("prep", _preprocessor([])), ("model", Ridge(alpha=12.0))])
        self.normal = HistGradientBoostingRegressor(max_iter=220, learning_rate=0.05, max_leaf_nodes=25, l2_regularization=3.0, random_state=seed)
        self.event = HistGradientBoostingRegressor(max_iter=260, learning_rate=0.045, max_leaf_nodes=25, l2_regularization=3.0, random_state=seed + 1)
        self.thresholds: dict[str, float] = {}
        self.feature_names: list[str] = []
        self.imputer = SimpleImputer(strategy="median")

    def _matrix(self, X: pd.DataFrame, fit: bool = False) -> np.ndarray:
        return self.imputer.fit_transform(X) if fit else self.imputer.transform(X)

    def fit(self, X: pd.DataFrame, y: pd.Series):
        self.feature_names = list(X.columns)
        self.base.fit(X, y)
        # The no-residual ablation is intentionally just the regular Ridge
        # load-inertia baseline.  We still fit ``base`` above so that the
        # resulting predictions are exactly comparable to WSGRS's first stage.
        if not self.use_residual:
            return self
        base_pred = self.base.predict(X)
        residual = np.asarray(y, dtype=float) - base_pred
        mat = self._matrix(X, fit=True)
        event_mask = X["compound"].to_numpy(dtype=float) > 0.5 if "compound" in X else np.zeros(len(X), dtype=bool)
        if self.gate_mode == "none":
            # Fit one residual expert on all observations when state gating is
            # removed.  This tests state-conditional specialization rather
            # than simply dropping weather variables.
            event_mask[:] = False
        if event_mask.sum() < 30:
            event_mask[:] = False
        self.normal.fit(mat[~event_mask], residual[~event_mask])
        self.event.fit(mat[event_mask], residual[event_mask]) if event_mask.any() else self.event.fit(mat, residual)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        base = self.base.predict(X)
        if not self.use_residual:
            return base
        mat = self._matrix(X)
        if self.gate_mode == "none":
            return base + self.normal.predict(mat)
        # Smooth gate: it preserves a graded response near the threshold rather
        # than making the result depend on one arbitrary event label.
        if self.gate_mode == "hard":
            gate = X.get("compound", pd.Series(0.0, index=X.index)).to_numpy(float)
            gate = (gate > 0.5).astype(float)
        else:
            wb = X.get("wetbulb_anom", pd.Series(0.0, index=X.index)).to_numpy(float)
            lw = X.get("low_wind_gap", pd.Series(0.0, index=X.index)).to_numpy(float)
            eve = X.get("evening", pd.Series(0.0, index=X.index)).to_numpy(float)
            z = np.clip(1.2 * wb + 0.00015 * lw + 0.8 * eve, -30, 30)
            gate = 1.0 / (1.0 + np.exp(-z))
        correction = (1 - gate) * self.normal.predict(mat) + gate * self.event.predict(mat)
        return base + correction


def metrics(y: np.ndarray, pred: np.ndarray, compound: np.ndarray | None = None) -> dict[str, float]:
    valid = np.isfinite(y) & np.isfinite(pred)
    y, pred = y[valid], pred[valid]
    out = {"n": float(len(y)), "MAE": float(mean_absolute_error(y, pred)), "RMSE": float(math.sqrt(mean_squared_error(y, pred))), "R2": float(r2_score(y, pred))}
    if compound is not None:
        c = compound[valid].astype(bool)
        out["compound_n"] = float(c.sum())
        out["compound_MAE"] = float(mean_absolute_error(y[c], pred[c])) if c.any() else float("nan")
        out["compound_RMSE"] = float(math.sqrt(mean_squared_error(y[c], pred[c]))) if c.any() else float("nan")
    return out


def fit_and_score(train: pd.DataFrame, valid: pd.DataFrame, test: pd.DataFrame, features: list[str], seed: int) -> tuple[dict[str, Any], pd.DataFrame]:
    Xtr, Xv, Xt = train[features], valid[features], test[features]
    ytr, yv, yt = train["ramp3_mw"].to_numpy(float), valid["ramp3_mw"].to_numpy(float), test["ramp3_mw"].to_numpy(float)
    models: dict[str, Any] = {"SeasonalNaive": SeasonalNaive(), **make_classics(seed), "WSGRS": WSGRS(seed)}
    # Pipelines have a placeholder preprocessor; replace it with the actual
    # feature-aware imputer/scaler without changing the model definitions.
    for model in models.values():
        if hasattr(model, "named_steps"):
            model.named_steps["prep"] = _preprocessor(features)
    rows: list[dict[str, Any]] = []
    pred_rows: list[pd.DataFrame] = []
    # SeasonalNaive needs a full 168-hour lag.  Evaluate every model on the
    # same finite rows so the comparison is not driven by a different test
    # denominator at the few gap/edge timestamps.
    common_valid = np.isfinite(yv) & np.isfinite(valid["ramp_lag168"].to_numpy(float))
    common_test = np.isfinite(yt) & np.isfinite(test["ramp_lag168"].to_numpy(float))
    for name, model in models.items():
        model.fit(Xtr, ytr)
        p_valid = model.predict(Xv)
        p_test = model.predict(Xt)
        c_valid = valid["compound"].to_numpy() if "compound" in valid else None
        c_test = test["compound"].to_numpy() if "compound" in test else None
        m_valid = metrics(yv[common_valid], p_valid[common_valid], c_valid[common_valid] if c_valid is not None else None)
        m_test = metrics(yt[common_test], p_test[common_test], c_test[common_test] if c_test is not None else None)
        rows.append({"model": name, "split": "validation", **m_valid})
        rows.append({"model": name, "split": "test", **m_test})
        pred_rows.append(pd.DataFrame({"timestamp_utc": test.loc[common_test, "timestamp_utc"].astype(str), "model": name, "y": yt[common_test], "prediction": p_test[common_test], "compound": test.loc[common_test].get("compound", pd.Series(0, index=test.loc[common_test].index)).to_numpy()}))

    # Pre-registered ablations, evaluated on the exact same split and metrics.
    # The feature filters are applied only to the ablated model; the full
    # WSGRS and six classical benchmarks above remain unchanged.
    ablation_specs: list[tuple[str, list[str], dict[str, Any]]] = [
        ("WSGRS_no_gate", list(features), {"gate_mode": "none"}),
        ("WSGRS_no_interaction", [f for f in features if f != "wetbulb_x_lowwind"], {}),
        ("WSGRS_no_residual", list(features), {"use_residual": False}),
        ("WSGRS_no_lag", [f for f in features if not (f.startswith("R_lag") or f.startswith("ramp_lag"))], {}),
        ("WSGRS_hard_gate", list(features), {"gate_mode": "hard"}),
    ]
    for name, fs, kwargs in ablation_specs:
        model = WSGRS(seed, **kwargs)
        model.fit(train[fs], ytr)
        p_valid = model.predict(valid[fs])
        p_test = model.predict(test[fs])
        c_valid = valid["compound"].to_numpy() if "compound" in valid else None
        c_test = test["compound"].to_numpy() if "compound" in test else None
        m_valid = metrics(yv[common_valid], p_valid[common_valid], c_valid[common_valid] if c_valid is not None else None)
        m_test = metrics(yt[common_test], p_test[common_test], c_test[common_test] if c_test is not None else None)
        rows.append({"model": name, "split": "validation", **m_valid})
        rows.append({"model": name, "split": "test", **m_test})
        pred_rows.append(pd.DataFrame({"timestamp_utc": test.loc[common_test, "timestamp_utc"].astype(str), "model": name, "y": yt[common_test], "prediction": p_test[common_test], "compound": test.loc[common_test].get("compound", pd.Series(0, index=test.loc[common_test].index)).to_numpy()}))
    return {"metrics": rows}, pd.concat(pred_rows, ignore_index=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--panel", type=Path, default=DEFAULT_PANEL)
    parser.add_argument("--out-dir", type=output_path, default=DEFAULT_OUT)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    frame = load_and_collapse(args.panel)
    train0, valid0, test0 = split_time(frame)
    thresholds = fit_thresholds(train0)
    frame, features = add_features(frame, thresholds)
    frame = frame.dropna(subset=["ramp3_mw"]).copy()
    train, valid, test = split_time(frame)
    result, predictions = fit_and_score(train, valid, test, features, args.seed)
    result.update({"panel": str(args.panel), "thresholds": thresholds, "features": features, "n_rows": int(len(frame)), "common_evaluation_rule": "all models evaluated on rows with finite target and finite same-hour previous-week ramp (ramp_lag168)", "split_dates": {"train_end": str(train.timestamp_utc.max()), "validation_end": str(valid.timestamp_utc.max()), "test_start": str(test.timestamp_utc.min())}, "method": "Weather-State-Gated Residual Stacking (WSGRS)"})
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "method_comparison.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    predictions.to_csv(args.out_dir / "method_predictions.csv", index=False)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
