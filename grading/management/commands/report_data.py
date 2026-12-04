"""Write the numbers the printed reports read (#57): report/data/*.json.

Run it on the demo or live data before `typst compile`; the committed files
come from the demo data, so the template always builds.
"""

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from grading.department import overview


def _number(value):
    return None if value is None else float(value)


class Command(BaseCommand):
    help = "Write report/data/po_overview.json for the Typst reports."

    def add_arguments(self, parser):
        parser.add_argument("--output", default=str(Path(settings.BASE_DIR) / "report" / "data"))

    def handle(self, *args, **options):
        data = overview()
        out = {
            "target": float(data["target"]),
            "terms": [str(term) for term in data["terms"]],
            "outcomes": [
                {
                    "code": row["po"].code,
                    "description": row["po"].description,
                    "mean": _number(row["mean"]),
                    "terms": [_number(cell["value"]) for cell in row["cells"]],
                    "action": None if row["action"] is None else {
                        "text": row["action"].text,
                        "mean_then": _number(row["action"].score_then),
                        "written": row["action"].updated_at.date().isoformat(),
                        "by": row["action"].updated_by.get_full_name() if row["action"].updated_by else "",
                    },
                    "weakest": [
                        {"course": c["offering"].course.code, "mean": _number(c["mean"])}
                        for c in row.get("courses", [])
                    ],
                }
                for row in data["rows"]
            ],
        }
        folder = Path(options["output"])
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "po_overview.json"
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
        self.stdout.write(f"wrote {path}")
