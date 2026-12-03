"""Velocity and who did what per sprint, from the GitHub milestones (report section 2).

Reads every "Sprint N" milestone with `gh api`, counts the "points: N" labels of
the closed issues, and writes two CSV files for the final report plus a
markdown summary on stdout:

    python scripts/sprint_stats.py            # writes docs/report-data/
    python scripts/sprint_stats.py --check    # also compares with docs/sprints.md

Needs the GitHub CLI, signed in. Pull requests are not counted, only issues.
"""

import argparse
import csv
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

REPO = "rmz-oz/aculator"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "report-data"


def gh(path):
    result = subprocess.run(
        ["gh", "api", "--paginate", path], check=True, capture_output=True, text=True
    )
    # --paginate concatenates JSON arrays: "][" between pages.
    return json.loads(result.stdout.replace("][", ","))


def points(issue):
    for label in issue["labels"]:
        match = re.fullmatch(r"points: (\d+)", label["name"])
        if match:
            return int(match.group(1))
    return 0


def sprints():
    milestones = [
        m for m in gh(f"repos/{REPO}/milestones?state=all&per_page=100")
        if re.fullmatch(r"Sprint \d+", m["title"])
    ]
    milestones.sort(key=lambda m: int(m["title"].split()[1]))
    for milestone in milestones:
        issues = [
            i for i in gh(f"repos/{REPO}/issues?milestone={milestone['number']}&state=all&per_page=100")
            if "pull_request" not in i
        ]
        yield milestone, issues


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare the velocity with docs/sprints.md")
    args = parser.parse_args()

    velocity_rows = []
    people_rows = []
    for milestone, issues in sprints():
        sprint = milestone["title"]
        done = [i for i in issues if i["state"] == "closed"]
        velocity_rows.append({
            "sprint": sprint,
            "end": (milestone["due_on"] or "")[:10],
            "state": milestone["state"],
            "issues": len(issues),
            "points": sum(map(points, issues)),
            "done_points": sum(map(points, done)),
            "open_issues": " ".join(f"#{i['number']}" for i in issues if i["state"] == "open"),
        })
        by_person = defaultdict(lambda: [0, 0])
        for issue in done:
            for person in [a["login"] for a in issue["assignees"]] or ["(nobody)"]:
                by_person[person][0] += 1
                by_person[person][1] += points(issue)
        for person, (count, total) in sorted(by_person.items()):
            people_rows.append({"sprint": sprint, "person": person, "issues_done": count, "points_done": total})

    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("velocity.csv", velocity_rows), ("who_did_what.csv", people_rows)):
        with open(OUT / name, "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    finished = [r for r in velocity_rows if r["state"] == "closed"]
    print("| Sprint | Ends | Done points | Of | Still open |")
    print("|---|---|---|---|---|")
    for r in velocity_rows:
        print(f"| {r['sprint']} | {r['end']} | {r['done_points']} | {r['points']} | {r['open_issues']} |")
    if finished:
        average = sum(r["done_points"] for r in finished) / len(finished)
        print(f"\nAverage velocity over {len(finished)} closed sprints: {average:.1f}")

    totals = defaultdict(int)
    for r in people_rows:
        totals[r["person"]] += r["points_done"]
    print("\n| Person | Points done |\n|---|---|")
    for person, total in sorted(totals.items(), key=lambda item: -item[1]):
        print(f"| {person} | {total} |")
    print(f"\nWrote {OUT.relative_to(ROOT)}/velocity.csv and who_did_what.csv")

    if args.check:
        text = (ROOT / "docs" / "sprints.md").read_text()
        written = re.findall(r"Velocity so far: ([\d, ]+)\.", text)
        claimed = [int(v) for v in written[-1].split(",")] if written else []
        measured = [r["done_points"] for r in finished][: len(claimed)]
        if claimed != measured:
            print(f"docs/sprints.md says {claimed}, GitHub says {measured}", file=sys.stderr)
            sys.exit(1)
        print(f"docs/sprints.md matches GitHub: {claimed}")


if __name__ == "__main__":
    main()
