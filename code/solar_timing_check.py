"""Re-estimate both archived event-shift conventions for the S5 text claim."""
import json

from deepening.mechanism_analysis import add_ramps, contrast_one
from main_effect_robustness import event_mask, prepare
from repo_paths import ANALYSIS, PANEL


def main() -> None:
    data = add_ramps(prepare(PANEL))
    dates = sorted(data.date.unique())
    train = data.loc[data.date < dates[int(len(dates) * 0.60)]]
    sample = data.month.between(5, 9) & data.hour.between(18, 20) & data.delta_solar_mw_3.notna()
    results = []
    for shift in (1, -1):
        event, specification = event_mask(data, train, 0.90, 0.20, shift)
        frame = data.loc[sample].copy()
        frame["event"] = event.loc[frame.index]
        frame["cell"] = frame.month.astype(str) + "_" + frame.hour.astype(str)
        results.append({"measurement_relative_to_origin_hours": -shift,
                        "requested_draws": 3000, "seed": 103, **specification,
                        **contrast_one(frame, "delta_solar_mw_3", n_boot=3000, seed=103)})
    output = ANALYSIS / "deepening" / "solar_timing_check.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
