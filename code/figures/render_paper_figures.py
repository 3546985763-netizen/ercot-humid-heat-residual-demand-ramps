"""Render all twelve figures cited by the two Chinese manuscripts."""
import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repo_paths import ANALYSIS, ARCHIVED, REPRODUCED, ROOT
from reproduce import environment

os.environ.update(environment(False))
from research import read_json, render
from render_supplementary_figures import render as render_supplementary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun-results", action="store_true", help="Plot rerun statistical data at full precision")
    args = parser.parse_args()
    output = REPRODUCED / "figures"
    project = read_json(Path(__file__).with_name("figure_spec.json"))
    archived = ARCHIVED / "observational"
    temporal = ARCHIVED / "method" / "independent_validation_temporal.json"
    if args.rerun_results:
        from figure_inputs import rebuild
        paths = rebuild(ANALYSIS, REPRODUCED / "figure_inputs")
        for dataset in project["datasets"]:
            name = Path(dataset["path"]).name
            if name in paths:
                dataset["path"] = str(paths[name].relative_to(ROOT))
    render(project, ROOT, output / "localized")
    render_supplementary(ANALYSIS if args.rerun_results else archived, temporal, output / "supplementary")


if __name__ == "__main__":
    main()
