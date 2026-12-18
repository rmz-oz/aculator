"""Write the boxes the phone read, labelled with the points the instructor kept, for fine tuning the digit model.

    python manage.py scan_training_data OUT.jsonl [--session TOKEN ...]

One line per group of boxes: the crop the phone sent, where each box sits in
it (pixels) and the digit each box holds, null when unknown. The label is the table's value after the
instructor's corrections. A question counts when the instructor typed it, the
model was sure, or the sum matches the written total; the total counts only
when it matches the sum. The ones digit is always labelled; the tens box
only when the points are 10 or more, because a single digit may be written as
"0 7" or as "_ 7". The fine tuning script is train_from_scans.py in
aculator_model.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand

from grading.models import ScanSheet
from grading.scan import CONFIDENT, strip_layout

PX_PER_MM = 3  # the crops the phone sends (scan_phone.js cropOf)
MARGIN_MM = 0.5


def box_pixels(boxes):
    """Where each box of a group sits in the group's crop, as [left, top, right, bottom]."""
    x0, y0 = boxes[0][0] - MARGIN_MM, boxes[0][1] - MARGIN_MM
    return [[round((x - x0) * PX_PER_MM), round((y - y0) * PX_PER_MM),
             round((x + w - x0) * PX_PER_MM), round((y + h - y0) * PX_PER_MM)] for x, y, w, h in boxes]


def labels_for(value, count):
    """Box labels for a value written right aligned in count boxes; None where unknown."""
    if value is None:
        return [None] * count
    digits = [int(c) for c in str(value)]
    if len(digits) > count:
        return [None] * count
    labels = [None] * (count - len(digits)) + digits
    if value < 10 and count == 2:
        labels[0] = None
    return labels


class Command(BaseCommand):
    help = "Write labelled box images from read cover sheets, for fine tuning the digit model."

    def add_arguments(self, parser):
        parser.add_argument("out")
        parser.add_argument("--session", action="append", help="Only these session tokens.")

    def handle(self, out, session=None, **options):
        sheets = ScanSheet.objects.select_related("session")
        if session:
            sheets = sheets.filter(session__token__in=session)
        groups = boxes = 0
        with Path(out).open("w") as f:
            for sheet in sheets:
                layout = strip_layout(len(sheet.session.question_max))
                adds_up = sheet.written_total is not None and sheet.written_total == sum(s or 0 for s in sheet.scores)
                values = [
                    score if (i in sheet.edited or adds_up or sheet.confidence[i] >= CONFIDENT) else None
                    for i, score in enumerate(sheet.scores)
                ] + [sheet.written_total if adds_up else None]
                for g, (group, crop) in enumerate(zip(layout["groups"], sheet.crops)):
                    labels = labels_for(values[g], len(group["boxes"]))
                    if not crop.startswith("data:image/png;base64,") or all(d is None for d in labels):
                        continue
                    f.write(json.dumps({
                        "session": sheet.session.token, "student": sheet.student_number, "group": g,
                        "edited": g in sheet.edited, "crop": crop, "boxes": box_pixels(group["boxes"]),
                        "labels": labels, "inset": round(0.6 * PX_PER_MM, 2),
                    }) + "\n")
                    groups += 1
                    boxes += sum(d is not None for d in labels)
        self.stdout.write(f"{boxes} labelled boxes in {groups} groups written to {out}")
