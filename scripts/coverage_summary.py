"""Shrink `coverage json` to the numbers the CSE 311 report shows (CI and CD section).

    coverage json -o coverage-full.json
    python scripts/coverage_summary.py coverage-full.json test.log report/data/coverage.json
"""

import json
import re
import sys
from datetime import date
from pathlib import Path

AREAS = (
    ("Scoring engine", "aculator_engine/"),
    ("Management commands", "grading/management/"),
    ("Web app", "grading/"),
    ("Settings and URLs", "config/"),
)


def main(full_path, log_path, out_path):
    full = json.loads(Path(full_path).read_text())
    ran = re.search(r"^Ran (\d+) test", Path(log_path).read_text(), re.MULTILINE)
    areas = {name: [0, 0] for name, _prefix in AREAS}
    for path, data in full["files"].items():
        name = next(name for name, prefix in AREAS if path.startswith(prefix))
        summary = data["summary"]
        areas[name][0] += summary["covered_lines"] + summary.get("covered_branches", 0)
        areas[name][1] += summary["num_statements"] + summary.get("num_branches", 0)
    summary = {
        "date": date.today().isoformat(),
        "tests": int(ran.group(1)) if ran else None,
        "total": round(full["totals"]["percent_covered"], 1),
        "areas": [
            {"name": name, "percent": round(100 * hit / size, 1), "size": size}
            for name, (hit, size) in areas.items() if size
        ],
    }
    Path(out_path).write_text(json.dumps(summary, indent=2) + "\n")

if __name__ == "__main__":
    main(*sys.argv[1:])
