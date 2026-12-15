"""Paths for the delivered snapshots and writable reproduction outputs."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
FROZEN_DATA = ROOT / "data" / "processed"
ARCHIVED = ROOT / "results" / "archived"
REPRODUCED = ROOT / "results" / "reproduced"
PREPARED = REPRODUCED / "prepared"
ANALYSIS = REPRODUCED / "analysis"
EXPLORATORY = REPRODUCED / "exploratory"
INPUT_DATA = PREPARED if os.environ.get("ERCOT_USE_REBUILT_DATA") == "1" else FROZEN_DATA
PANEL = INPUT_DATA / "study_panel.csv"
PAIRED_WEATHER = ANALYSIS / "independent_validation_weather_panel.csv"


def output_path(value: str) -> Path:
    path = Path(value).resolve()
    if not path.is_relative_to(REPRODUCED.resolve()):
        raise ValueError("Output must be inside results/reproduced/")
    return path


def plotting_environment() -> dict[str, str]:
    cache = ROOT / ".cache"
    (cache / "matplotlib").mkdir(parents=True, exist_ok=True)
    return {"MPLBACKEND": "Agg", "MPLCONFIGDIR": str(cache / "matplotlib"), "XDG_CACHE_HOME": str(cache)}
