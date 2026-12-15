"""Optional WSGRS gate replacement run, separate from observed-data estimates."""
import json

import numpy as np
import pandas as pd

from main_effect_robustness import block_bootstrap, event_mask, prepare
from method_experiment import WSGRS, add_features, fit_thresholds, load_and_collapse, split_time
from repo_paths import PANEL, REPRODUCED


def fit_gate_off(panel: Path, d: pd.DataFrame, train_raw: pd.DataFrame, n_boot: int, seed: int) -> dict[str, Any]:
    """Apply frozen WSGRS on test rows and compare smooth gate vs normal expert."""
    mf = load_and_collapse(panel)
    tr0, _, _ = split_time(mf)
    thresholds = fit_thresholds(tr0)
    mf, features = add_features(mf, thresholds)
    mf = mf.dropna(subset=["ramp3_mw"]).copy()
    tr, _, te = split_time(mf)
    model = WSGRS(seed)
    model.fit(tr[features], tr["ramp3_mw"].to_numpy(float))
    actual = model.predict(te[features])
    mat = model._matrix(te[features])
    off = model.base.predict(te[features]) + model.normal.predict(mat)
    # Strict month x hour P20 event definition, aligned by timestamp.
    ev, info = event_mask(d, train_raw, 0.90, 0.20, 0)
    lookup = pd.Series(ev.to_numpy(bool), index=d["timestamp_utc"])
    tev = te["timestamp_utc"].map(lookup).fillna(False).to_numpy(bool)
    q = te[["timestamp_utc", "local_date"]].copy() if "local_date" in te else te[["timestamp_utc"]].copy()
    q["date"] = te["timestamp_utc"].dt.tz_convert("America/Chicago").dt.date.astype(str).to_numpy()
    q["event"] = tev
    q["delta_ramp"] = actual - off
    q["delta_stress"] = -q["delta_ramp"]
    q = q.loc[q["event"] | (~q["event"])].copy()
    # Restrict to the same evening/warm target window and test period.
    loc = te["timestamp_utc"].dt.tz_convert("America/Chicago")
    q = q.loc[loc.dt.month.between(5, 9).to_numpy() & loc.dt.hour.between(18, 20).to_numpy()]
    def summ(col: str) -> dict[str, Any]:
        a = q.loc[q.event, col].to_numpy(float); b = q.loc[~q.event, col].to_numpy(float)
        out = {"event_n": int(len(a)), "nonevent_n": int(len(b)), "event_mean": float(np.mean(a)) if len(a) else float("nan"), "nonevent_mean": float(np.mean(b)) if len(b) else float("nan"), "difference_event_minus_nonevent": float(np.mean(a)-np.mean(b)) if len(a) and len(b) else float("nan")}
        # Reuse bootstrap's expected column names.
        z = q.rename(columns={col: "value"})
        out["date_block_bootstrap"] = block_bootstrap(z, "value", n_boot, seed)
        return out
    return {"model": "WSGRS", "counterfactual": "replace smooth/event correction by normal-state residual expert while keeping observed features/lags", "thresholds": info, "test_rows": int(len(q)), "delta_ramp": summ("delta_ramp"), "delta_stress": summ("delta_stress")}


def main():
    data = prepare(PANEL)
    dates = sorted(data["date"].unique())
    train = data.loc[data["date"] < dates[int(len(dates) * 0.60)]]
    result = fit_gate_off(PANEL, data, train, n_boot=1000, seed=42)
    output = REPRODUCED / "method" / "wsgrs_gate_off.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
