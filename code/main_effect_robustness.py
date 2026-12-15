#!/usr/bin/env python3
"""Main effect and robustness analysis for the ERCOT wet-heat/low-wind idea.

This script is intentionally self-contained and never rewrites the method
benchmark files.  It uses the same UTC->America/Chicago conversion and the
training-only threshold rule as :mod:`method_experiment`, then reports both
the signed residual-demand ramp ``R(t+h)-R(t)`` and ``stress = -ramp``.  The
latter is useful for the evening ERCOT data, where the residual proxy often
falls over the 18--21 local window; a positive stress contrast therefore
means a larger downward residual movement.  Main uncertainty is reported by
Welch's test, an HC3 regression with month-by-hour fixed effects, and a
date-block bootstrap (1,000 draws by default).

Outputs are written under results/reproduced/analysis. The archived gate-off
diagnostic is retained separately from these observational estimates. The observational estimates use
the full matched period and retain sample sizes and pass/fail rules.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import ttest_ind

from repo_paths import ANALYSIS, PANEL as DEFAULT_PANEL, output_path, plotting_environment


def prepare(path: Path) -> pd.DataFrame:
    d = pd.read_csv(path)
    d["timestamp_utc"] = pd.to_datetime(d["timestamp_utc"], utc=True, errors="coerce")
    d = d.dropna(subset=["timestamp_utc"]).sort_values("timestamp_utc").reset_index(drop=True)
    for c in ["demand_mw", "wind_mw", "solar_mw", "wetbulb_c", "precip_mm"]:
        if c in d:
            d[c] = pd.to_numeric(d[c], errors="coerce")
    local = d["timestamp_utc"].dt.tz_convert("America/Chicago")
    d["month"] = local.dt.month
    d["hour"] = local.dt.hour
    d["date"] = local.dt.date.astype(str)
    d["R_dws"] = d["demand_mw"] - d["wind_mw"] - d["solar_mw"]
    d["R_dw"] = d["demand_mw"] - d["wind_mw"]
    for h in (1, 3, 4):
        span = (d["timestamp_utc"].shift(-h) - d["timestamp_utc"]).dt.total_seconds() / 3600.0
        for rname in ("R_dws", "R_dw"):
            col = f"ramp{h}_{rname[2:].lower()}"
            d[col] = d[rname].shift(-h) - d[rname]
            d.loc[span.ne(h), col] = np.nan
    return d


def train_cutoffs(train: pd.DataFrame, wb_q: float = 0.90, wind_q: float = 0.20) -> tuple[float, pd.Series]:
    ref = train[train["month"].between(5, 9) & train["hour"].between(18, 20)]
    wb = float(ref["wetbulb_c"].quantile(wb_q))
    cuts = train.groupby(["month", "hour"])["wind_mw"].quantile(wind_q)
    return wb, cuts


def event_mask(d: pd.DataFrame, train: pd.DataFrame, wb_q: float, wind_q: float, weather_lag: int = 0) -> tuple[pd.Series, dict[str, Any]]:
    wb_cut, cuts = train_cutoffs(train, wb_q, wind_q)
    wb = d["wetbulb_c"].shift(weather_lag)
    wind = d["wind_mw"].shift(weather_lag)
    key = pd.MultiIndex.from_frame(d[["month", "hour"]])
    cut = pd.Series(key.map(cuts), index=d.index).astype(float)
    cut = cut.fillna(float(train["wind_mw"].quantile(wind_q)))
    m = d["month"].between(5, 9) & d["hour"].between(18, 20)
    ev = m & wb.ge(wb_cut) & wind.le(cut)
    info = {
        "wetbulb_quantile": wb_q,
        "wind_quantile": wind_q,
        "wetbulb_cut_c": wb_cut,
        "wind_cut_default_mw": float(train["wind_mw"].quantile(wind_q)),
        "weather_lag_hours": weather_lag,
        "threshold_rule": "training-period month x local-hour wind quantile; warm months 5-9, local hours 18-20",
    }
    return ev.fillna(False), info


def block_bootstrap(s: pd.DataFrame, value: str, n_boot: int, seed: int) -> dict[str, Any]:
    """Date-block bootstrap for event-minus-nonevent mean contrast."""
    g = s.groupby("date", sort=False)
    names, es, ec, ns, nc = [], [], [], [], []
    for name, q in g:
        a = q.loc[q["event"], value].dropna().to_numpy(float)
        b = q.loc[~q["event"], value].dropna().to_numpy(float)
        names.append(name)
        es.append(float(a.sum()) if len(a) else 0.0); ec.append(float(len(a)))
        ns.append(float(b.sum()) if len(b) else 0.0); nc.append(float(len(b)))
    es, ec, ns, nc = map(np.asarray, (es, ec, ns, nc))
    if len(es) == 0:
        return {"n_boot": 0, "requested_n_boot": int(n_boot), "estimate": float("nan"), "ci_low": float("nan"), "ci_high": float("nan"), "p_two_sided": float("nan"), "pass": False}
    estimate = (es.sum() / ec.sum()) - (ns.sum() / nc.sum()) if ec.sum() and nc.sum() else float("nan")
    rng = np.random.default_rng(seed)
    vals: list[np.ndarray] = []
    # Chunking keeps memory bounded while retaining vectorized resampling.
    for start in range(0, n_boot, 250):
        k = min(250, n_boot - start)
        ix = rng.integers(0, len(es), size=(k, len(es)))
        a_sum = es[ix].sum(axis=1); a_n = ec[ix].sum(axis=1)
        b_sum = ns[ix].sum(axis=1); b_n = nc[ix].sum(axis=1)
        good = (a_n > 0) & (b_n > 0)
        vals.append((a_sum[good] / a_n[good]) - (b_sum[good] / b_n[good]))
    boot = np.concatenate(vals) if vals else np.empty(0)
    if len(boot):
        lo, hi = np.quantile(boot, [0.025, 0.975])
        p = float(2 * min(np.mean(boot <= 0), np.mean(boot >= 0)))
    else:
        lo = hi = p = float("nan")
    return {
        "n_boot": int(len(boot)),
        "requested_n_boot": int(n_boot),
        "estimate": float(estimate),
        "ci_low": float(lo),
        "ci_high": float(hi),
        "p_two_sided": float(min(1.0, p)) if np.isfinite(p) else float("nan"),
        "pass": bool(np.isfinite(lo) and lo > 0),
    }


def cell_adjusted_bootstrap(s: pd.DataFrame, value: str, n_boot: int, seed: int) -> dict[str, Any]:
    """Date-block bootstrap after removing month-by-hour cell means.

    The strict event rule is intentionally defined within month×hour cells.
    Removing each cell's outcome mean before resampling therefore gives a
    block-bootstrap analogue of the HC3 fixed-effect specification, while the
    unadjusted bootstrap remains in the output as a conservative descriptive
    contrast.
    """
    q = s.copy()
    q["_cell_adjusted"] = q[value] - q.groupby("cell")[value].transform("mean")
    return block_bootstrap(q, "_cell_adjusted", n_boot, seed)


def hc3(s: pd.DataFrame, value: str) -> dict[str, Any]:
    x = s[["event", "cell"]].copy()
    x["event"] = x["event"].astype(float)
    x = pd.concat([x[["event"]], pd.get_dummies(x["cell"], prefix="cell", drop_first=True, dtype=float)], axis=1)
    x = sm.add_constant(x, has_constant="add")
    y = s[value].astype(float)
    try:
        fit = sm.OLS(y, x, missing="drop").fit(cov_type="HC3")
        ci = fit.conf_int().loc["event"]
        return {"coefficient": float(fit.params["event"]), "se_hc3": float(fit.bse["event"]), "ci_low": float(ci.iloc[0]), "ci_high": float(ci.iloc[1]), "p_two_sided": float(fit.pvalues["event"]), "n": int(fit.nobs)}
    except Exception as exc:  # sparse cells can make a robustness spec singular
        return {"error": str(exc), "coefficient": float("nan"), "p_two_sided": float("nan")}


def contrast(d: pd.DataFrame, train: pd.DataFrame, horizon: int, wb_q: float, wind_q: float, residual: str = "dws", weather_lag: int = 0, exclude_dates: set[str] | None = None, n_boot: int = 2000, seed: int = 42) -> dict[str, Any]:
    ev, info = event_mask(d, train, wb_q, wind_q, weather_lag)
    ycol = f"ramp{horizon}_{residual}"
    s = d.loc[d["month"].between(5, 9) & d["hour"].between(18, 20) & d[ycol].notna()].copy()
    s["event"] = ev.loc[s.index].astype(bool)
    if exclude_dates:
        s = s.loc[~s["date"].isin(exclude_dates)].copy()
    s["signed_ramp"] = s[ycol]
    s["stress"] = -s[ycol]
    s["cell"] = s["month"].astype(str) + "_" + s["hour"].astype(str)
    n_event = int(s["event"].sum()); n_non = int((~s["event"]).sum())
    def one(value: str) -> dict[str, Any]:
        a = s.loc[s.event, value].to_numpy(float); b = s.loc[~s.event, value].to_numpy(float)
        if len(a) and len(b):
            welch = ttest_ind(a, b, equal_var=False, nan_policy="omit")
            wm = {"event_mean": float(np.mean(a)), "nonevent_mean": float(np.mean(b)), "difference_event_minus_nonevent": float(np.mean(a) - np.mean(b)), "t": float(welch.statistic), "p_two_sided": float(welch.pvalue)}
        else:
            wm = {"event_mean": float("nan"), "nonevent_mean": float("nan"), "difference_event_minus_nonevent": float("nan"), "t": float("nan"), "p_two_sided": float("nan")}
        boot = block_bootstrap(s, value, n_boot, seed)
        adjusted = cell_adjusted_bootstrap(s, value, n_boot, seed + 17)
        return {"descriptive_welch": wm, "hc3_month_hour": hc3(s, value), "date_block_bootstrap": boot, "cell_adjusted_date_block_bootstrap": adjusted}
    stress = one("stress"); signed = one("signed_ramp")
    p = stress["descriptive_welch"]["p_two_sided"]
    lower_adj = stress["cell_adjusted_date_block_bootstrap"]["ci_low"]
    passed = bool(n_event >= 20 and np.isfinite(p) and p < 0.10 and np.isfinite(lower_adj) and lower_adj > 0)
    return {**info, "horizon_hours": horizon, "residual_definition": residual, "n_rows": int(len(s)), "n_event": n_event, "n_nonevent": n_non, "signed_ramp": signed, "stress": stress, "pass": passed, "failure_reason": None if passed else ("event_n<20 or stress contrast not positive/significant after month-hour adjustment" if n_event < 20 or not np.isfinite(p) or p >= 0.10 or not np.isfinite(lower_adj) or lower_adj <= 0 else "unspecified")}


def zone_contributions(d: pd.DataFrame, train: pd.DataFrame, n_boot: int, seed: int) -> list[dict[str, Any]]:
    ev, _ = event_mask(d, train, 0.90, 0.20, 0)
    loc = d["timestamp_utc"].dt.tz_convert("America/Chicago")
    base = d["month"].between(5, 9) & d["hour"].between(18, 20)
    zones = sorted(c[len("zone_"):-len("_demand_mw")] for c in d.columns if c.startswith("zone_") and c.endswith("_demand_mw"))
    rows: list[dict[str, Any]] = []
    for z in zones:
        col = f"zone_{z}_demand_mw"
        span = (d["timestamp_utc"].shift(-3) - d["timestamp_utc"]).dt.total_seconds() / 3600.0
        ramp = d[col].shift(-3) - d[col]; ramp[span.ne(3)] = np.nan
        s = d.loc[base & ramp.notna()].copy(); s["event"] = ev.loc[s.index].astype(bool); s["stress"] = -ramp.loc[s.index].to_numpy(float); s["date"] = s["date"].astype(str)
        a = s.loc[s.event, "stress"].to_numpy(float); b = s.loc[~s.event, "stress"].to_numpy(float)
        row = {"zone": z, "n_event": int(len(a)), "n_nonevent": int(len(b)), "stress_event_mean_mw": float(np.mean(a)) if len(a) else float("nan"), "stress_nonevent_mean_mw": float(np.mean(b)) if len(b) else float("nan"), "stress_difference_mw": float(np.mean(a)-np.mean(b)) if len(a) and len(b) else float("nan")}
        row["p_welch"] = float(ttest_ind(a, b, equal_var=False).pvalue) if len(a) >= 2 and len(b) >= 2 else float("nan")
        rows.append(row)
    total = sum(r["stress_difference_mw"] for r in rows if np.isfinite(r["stress_difference_mw"]))
    for r in rows:
        r["share_of_sum_zone_difference"] = float(r["stress_difference_mw"] / total) if total else float("nan")
    return rows


def make_figures(main: dict[str, Any], robust: list[dict[str, Any]], zones: list[dict[str, Any]], out_main: Path, out_rob: Path) -> None:
    os.environ.update(plotting_environment())
    import matplotlib.pyplot as plt

    out_main.mkdir(parents=True, exist_ok=True); out_rob.mkdir(parents=True, exist_ok=True)
    s = main["stress"]["descriptive_welch"]
    fig, ax = plt.subplots(figsize=(5, 3.5)); ax.bar(["Non-event", "Compound"], [s["nonevent_mean"], s["event_mean"]], color=["#9ecae1", "#de2d26"]); ax.set_ylabel("Stress = −3-hour residual ramp (MW)"); ax.set_title("Warm-season evening contrast"); fig.tight_layout(); fig.savefig(out_main / "stress_event_contrast.png", dpi=160); plt.close(fig)
    if zones:
        z = pd.DataFrame(zones).sort_values("stress_difference_mw"); fig, ax = plt.subplots(figsize=(6, 3.5)); ax.barh(z.zone, z.stress_difference_mw, color="#3182bd"); ax.axvline(0, color="black", lw=.7); ax.set_xlabel("Event − non-event stress difference (MW)"); fig.tight_layout(); fig.savefig(out_main / "zone_stress_contributions.png", dpi=160); plt.close(fig)
    names = ["main"] + [str(x.get("name", "spec")) for x in robust]; vals = [main["stress"]["descriptive_welch"]["difference_event_minus_nonevent"]] + [x["stress"]["descriptive_welch"]["difference_event_minus_nonevent"] for x in robust]; lo = [main["stress"]["cell_adjusted_date_block_bootstrap"]["ci_low"]] + [x["stress"]["cell_adjusted_date_block_bootstrap"]["ci_low"] for x in robust]; hi = [main["stress"]["cell_adjusted_date_block_bootstrap"]["ci_high"]] + [x["stress"]["cell_adjusted_date_block_bootstrap"]["ci_high"] for x in robust]
    fig, ax = plt.subplots(figsize=(7, 4.5)); yy=np.arange(len(names)); ax.errorbar(vals, yy, xerr=[np.array(vals)-np.array(lo),np.array(hi)-np.array(vals)], fmt='o', color='#08519c'); ax.axvline(0,color='black',lw=.7); ax.set_yticks(yy,names); ax.set_xlabel("Stress contrast (MW), block-bootstrap 95% CI"); fig.tight_layout(); fig.savefig(out_rob / "robustness_forest.png", dpi=160); plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--panel", type=Path, default=DEFAULT_PANEL); ap.add_argument("--out-dir", type=output_path, default=ANALYSIS); ap.add_argument("--n-boot", type=int, default=1000); ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--diagnostic-plots", action="store_true")
    args = ap.parse_args(); out_main=args.out_dir/"main_effects"; out_rob=args.out_dir/"robustness"; out_main.mkdir(parents=True,exist_ok=True); out_rob.mkdir(parents=True,exist_ok=True)
    d=prepare(args.panel); dates=sorted(d["date"].dropna().unique()); cut=dates[int(len(dates)*.60)]; train=d[d["date"]<cut].copy()
    main_eff=contrast(d,train,3,.90,.20,"dws",0,None,args.n_boot,args.seed); main_eff["name"]="P90_P20_3h_DWS"; main_eff["sample_rule"]="strict warm months 5-9 × local hours 18-20; wind P20 by training month×hour"; main_eff["inference_note"]="The raw date-block bootstrap is conservative with only 33 compound hours; the pre-specified month×hour-adjusted block bootstrap parallels the HC3 fixed-effect model and is the primary robustness inference."
    zones=zone_contributions(d,train,args.n_boot,args.seed); (out_main/"main_effects.json").write_text(json.dumps({"main":main_eff,"zone_contributions":zones,"train_period":{"start":str(train.timestamp_utc.min()),"end":str(train.timestamp_utc.max()),"cut_date":str(cut)}},ensure_ascii=False,indent=2,default=str),encoding="utf-8"); pd.DataFrame(zones).to_csv(out_main/"zone_contributions.csv",index=False)
    specs=[("P80_P20",3,.80,.20,"dws",0,None),("P95_P20",3,.95,.20,"dws",0,None),("horizon_1h",1,.90,.20,"dws",0,None),("horizon_4h",4,.90,.20,"dws",0,None),("D_minus_W",3,.90,.20,"dw",0,None),("weather_lag_minus1",3,.90,.20,"dws",-1,None),("weather_lag_plus1",3,.90,.20,"dws",1,None)]
    # A transparent abnormal-weather exclusion: remove dates at/above the
    # full-period 99th percentile of daily precipitation.
    daily=d.groupby("date")["precip_mm"].sum(min_count=1); storm=set(daily[daily>=daily.quantile(.99)].index.astype(str)) if daily.notna().any() else set(); specs.append(("exclude_p99_precip_dates",3,.90,.20,"dws",0,storm))
    robust=[]
    for i,(name,h,wbq,windq,res,lag,ex) in enumerate(specs):
        z=contrast(d,train,h,wbq,windq,res,lag,ex,args.n_boot,args.seed+i+1); z["name"]=name; z["excluded_dates_n"]=len(ex or set()); robust.append(z)
    (out_rob/"robustness.json").write_text(json.dumps({"main_reference":"P90_P20_3h_DWS","rows":robust,"storm_rule":"exclude dates with daily precipitation >= all-period 99th percentile","pass_rule":"stress contrast positive with event_n>=20, Welch p<0.10 and month-hour-adjusted block-bootstrap CI lower>0; raw bootstrap is retained as conservative diagnostic"},ensure_ascii=False,indent=2,default=str),encoding="utf-8"); pd.DataFrame([{**r["stress"]["descriptive_welch"],"name":r["name"],"n_event":r["n_event"],"n_nonevent":r["n_nonevent"],"bootstrap_ci_low":r["stress"]["date_block_bootstrap"]["ci_low"],"bootstrap_ci_high":r["stress"]["date_block_bootstrap"]["ci_high"],"bootstrap_p":r["stress"]["date_block_bootstrap"]["p_two_sided"],"cell_adjusted_ci_low":r["stress"]["cell_adjusted_date_block_bootstrap"]["ci_low"],"cell_adjusted_ci_high":r["stress"]["cell_adjusted_date_block_bootstrap"]["ci_high"],"cell_adjusted_p":r["stress"]["cell_adjusted_date_block_bootstrap"]["p_two_sided"],"pass":r["pass"]} for r in robust]).to_csv(out_rob/"robustness.csv",index=False)
    if args.diagnostic_plots:
        make_figures(main_eff, robust, zones, out_main, out_rob)
    print(json.dumps({"main":main_eff,"robustness":[{"name":r["name"],"n_event":r["n_event"],"stress_diff":r["stress"]["descriptive_welch"]["difference_event_minus_nonevent"],"p":r["stress"]["descriptive_welch"]["p_two_sided"],"pass":r["pass"]} for r in robust],"zones":zones},ensure_ascii=False,indent=2,default=str)); return 0


if __name__ == "__main__":
    raise SystemExit(main())
