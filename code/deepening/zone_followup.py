#!/usr/bin/env python3
"""区域集中候选 F4 的 leave-one-zone-out 审计。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))
from main_effect_robustness import DEFAULT_PANEL, cell_adjusted_bootstrap, event_mask, hc3, prepare  # noqa: E402
from mechanism_analysis import add_ramps  # noqa: E402

from repo_paths import ANALYSIS

OUT = ANALYSIS / "deepening" / "zone_followup.json"
ZONES = ["COAS", "EAST", "FWES", "NRTH", "NCEN", "SCEN", "SOUT", "WEST"]


def main() -> int:
    d = add_ramps(prepare(DEFAULT_PANEL)); dates = sorted(d.date.unique()); cut = dates[int(len(dates) * .60)]; train = d.loc[d.date < cut]
    ev, info = event_mask(d, train, .90, .20, 0); d["event"] = ev.astype(bool); d["cell"] = d.month.astype(str) + "_" + d.hour.astype(str)
    m = d.month.between(5, 9) & d.hour.between(18, 20) & d.stress_3.notna()
    q = d.loc[m].copy(); out = []
    for z in ZONES:
        col = f"zone_{z}_demand_mw"
        if col not in q: continue
        # R_without_z = R - D_z, so stress_without_z = stress + Delta D_z.
        ts = pd.to_datetime(d.timestamp_utc, utc=True)
        dz = pd.to_numeric(d[col], errors="coerce").shift(-3) - pd.to_numeric(d[col], errors="coerce")
        span = (ts.shift(-3) - ts).dt.total_seconds().div(3600.0)
        dz = dz.where(span.eq(3))
        y = q.stress_3 + dz.loc[q.index]
        q["y"] = y
        zq = q[["date", "event", "cell", "y"]].dropna()
        h = hc3(zq.rename(columns={"y": "_v"}), "_v"); b = cell_adjusted_bootstrap(zq, "y", 3000, 1700 + len(out))
        out.append({"zone_removed": z, "n": int(len(zq)), "n_event": int(zq.event.sum()), "hc3": h, "cell_date_block": b})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"definition": "P90/P20 h=3 stress after removing each zone's demand contribution; not a causal regional intervention", "event_info": info, "rows": out}, ensure_ascii=False, indent=2, default=str), encoding="utf-8"); print(json.dumps({"out": str(OUT), "rows": len(out)}, ensure_ascii=False)); return 0


if __name__ == "__main__": raise SystemExit(main())

