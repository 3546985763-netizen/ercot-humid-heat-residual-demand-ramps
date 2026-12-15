"""Typeset the unmodified manuscript copies with the regenerated figures."""
import os
import shutil
import subprocess

from repo_paths import REPRODUCED, ROOT


def main():
    engine = shutil.which("xelatex")
    if engine is None:
        raise SystemExit("Install XeLaTeX and the TeX Live Chinese language packages.")
    paper = ROOT / "results" / "paper"
    staging = ROOT / ".cache" / "tex"
    output = REPRODUCED / "manuscripts"
    for directory in (staging, output, staging / "var", staging / "config"):
        directory.mkdir(parents=True, exist_ok=True)
    for name in ("main", "supplementary_material"):
        shutil.copyfile(paper / f"{name}.tex", staging / f"{name}.tex")
    for group in ("localized", "supplementary"):
        destination = staging / "build" / group
        destination.mkdir(parents=True, exist_ok=True)
        for expected in (paper / "figures" / group).glob("*.pdf"):
            regenerated = REPRODUCED / "figures" / group / expected.name
            shutil.copyfile(regenerated, destination / expected.name)
    env = {**os.environ, "TEXMFVAR": str(staging / "var"), "TEXMFCONFIG": str(staging / "config")}
    for name in ("main", "supplementary_material"):
        command = [engine, "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode", f"{name}.tex"]
        with (staging / f"{name}.stdout").open("w", encoding="utf-8") as log:
            for _ in range(3):
                subprocess.run(command, cwd=staging, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        shutil.copyfile(staging / f"{name}.pdf", output / f"{name}.pdf")


if __name__ == "__main__":
    main()
