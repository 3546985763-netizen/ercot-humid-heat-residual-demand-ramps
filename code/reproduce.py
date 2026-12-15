"""Rebuild inputs, rerun observational analyses, and render paper artifacts."""
import argparse
import os
import subprocess
import sys

from repo_paths import REPRODUCED, ROOT, plotting_environment

PREPARE = [
    "download_and_build_data.py",
    "download_fuel_api.py",
    "download_openmeteo_panel.py",
    "build_study_panel.py",
]
ANALYZE = [
    "main_effect_robustness.py",
    "independent_validation_ercot.py",
    "independent_validation_weather_panel.py",
    "deepening/zone_followup.py",
    "deepening/mechanism_analysis.py",
    "deepening/mechanism_sensitivity.py",
    "deepening/mechanism_noaa_validation.py",
    "deepening/path_attenuation.py",
    "deepening/moderation_cluster.py",
    "deepening/moderation_noaa_validation.py",
    "deepening/mitigation_followup.py",
    "solar_timing_check.py",
]
AUDIT = ["common_sample_audit.py", "independent_validation_temporal.py"]
FIGURES = ["figures/render_paper_figures.py"]
TABLES = ["paper_tables.py"]
OBSERVATIONAL_WORKFLOW = ["prepare", "analyze", "audit", "figures", "tables"]
STAGES = {
    "prepare": PREPARE,
    "analyze": ANALYZE,
    "audit": AUDIT,
    "figures": FIGURES,
    "tables": TABLES,
    "compile": ["compile_manuscripts.py"],
    "benchmark": ["method_experiment.py"],
    "ablation": ["run_ablation.py"],
    "gate": ["rerun_gate_diagnostic.py"],
}


def environment(use_rebuilt: bool) -> dict[str, str]:
    cache = ROOT / ".cache"
    (cache / "tmp").mkdir(parents=True, exist_ok=True)
    return {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        **plotting_environment(),
        "JOBLIB_TEMP_FOLDER": str(cache / "tmp"),
        "TMPDIR": str(cache / "tmp"),
        "TMP": str(cache / "tmp"),
        "TEMP": str(cache / "tmp"),
        "OPENBLAS_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "ERCOT_USE_REBUILT_DATA": "1" if use_rebuilt else "0",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*STAGES, "all"])
    parser.add_argument("--rerun-results", action="store_true", help="Use rerun observational outputs for figures and tables")
    parser.add_argument("--rebuilt", action="store_true", help="Analyze inputs from the prepare stage")
    args = parser.parse_args()
    stages = OBSERVATIONAL_WORKFLOW if args.stage == "all" else [args.stage]
    env = environment(args.rebuilt or args.stage == "all")
    for stage in stages:
        for script in STAGES[stage]:
            print(f"[{stage}] {script}", flush=True)
            command = [sys.executable, "-B", "code/" + script]
            if stage in {"figures", "tables"} and (args.rerun_results or args.stage == "all"):
                command.append("--rerun-results")
            if stage == "ablation":
                command.extend(["--max-iter", "220"])
            subprocess.run(command, check=True, cwd=ROOT, env=env)
    print("Outputs:", REPRODUCED.relative_to(ROOT))


if __name__ == "__main__":
    main()
