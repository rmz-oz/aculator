"""The class about to graduate, with the level of every student in every outcome (MÜDEK report template 3.2, clause 3.3.3)."""

import re
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils.translation import gettext as _
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from aculator_engine import display

from .access import STUDENT
from .department import SEASON_ORDER, _po_order
from .models import Enrollment, GraduatingStudent, ProgramOutcome, Term
from .parts import components_by_po, student_parts, text_of
from .ring import outcome_names
from .target import po_target
from .weak_po import current_term

YEARS = 4  # of the programme


def class_year():
    """The summer in which this year's last class graduates, or None before the first term."""
    term = current_term()
    return term and term.year + (term.season == Term.Season.FALL)


def _suggested(year):
    """Whoever takes a course now and started four years ago, or takes a fourth year course."""
    term, first, now, late = current_term(), {}, set(), set()
    for student, term_year, season, term_id, code in Enrollment.objects.values_list("student", "offering__term__year", "offering__term__season", "offering__term", "offering__course__code"):
        key = (term_year, SEASON_ORDER[season])
        first[student] = min(first.get(student, key), key)
        if term_id == term.pk:
            now.add(student)
            if re.match(r"\D*4", code):
                late.add(student)
    start = (year - YEARS, SEASON_ORDER[Term.Season.FALL])
    return {s for s in now if first[s] <= start} | late


def graduates():
    """The list with the scores, and how much of the class has reached each outcome and each part."""
    year, target = class_year(), Decimal(po_target())
    if year is None:
        return {"year": None, "saved": False, "students": [], "outcomes": []}
    ids = set(GraduatingStudent.objects.filter(year=year).values_list("student", flat=True))
    saved = bool(ids)
    ids = ids or _suggested(year)
    names, there = outcome_names(), components_by_po()
    pos = [{"po": po, "name": names.get(po.code, ""), "parts": [{"part": p, "text": text_of(p), "reached": 0} for p in there.get(po.pk, [])], "reached": 0, "scored": 0}
           for po in sorted(ProgramOutcome.objects.all(), key=lambda po: _po_order(po.code))]
    scores, students = student_parts(list(ids)), []
    for student in get_user_model().objects.filter(pk__in=ids).order_by("username"):
        mine, cells = scores.get(student.pk, {}), []
        for line in pos:
            values = [mine.get(p["part"].pk) for p in line["parts"]]
            shown = [display(v) for v in values]
            known = [v for v in values if v is not None]
            reached = bool(values) and None not in values and min(shown) >= target
            low = any(v is not None and v < target for v in shown)
            for part, value in zip(line["parts"], shown, strict=True):
                part["reached"] += value is not None and value >= target
            line["reached"] += reached
            line["scored"] += bool(known)
            cells.append({"score": display(sum(known) / len(known)) if known else None, "low": low, "reached": reached, "parts": shown})
        students.append({"student": student, "name": student.get_full_name(), "cells": cells, "reached": sum(c["reached"] for c in cells)})
    return {"year": year, "saved": saved, "students": students, "outcomes": pos, "all": sum(s["reached"] == len(pos) for s in students),
            "complete": sum(all(c["parts"] and None not in c["parts"] for c in s["cells"]) for s in students)}


@transaction.atomic
def save(ids, numbers):
    """The head's list for this year. Returns the numbers that belong to no student here."""
    year, people = class_year(), get_user_model().objects.filter(groups__name=STUDENT)
    if year is None:
        return []
    found = dict(people.filter(username__in=numbers).values_list("username", "pk"))
    keep = set(people.filter(pk__in=ids).values_list("pk", flat=True)) | set(found.values())
    GraduatingStudent.objects.exclude(year=year, student__in=keep).filter(year=year).delete()
    for student in keep:
        GraduatingStudent.objects.update_or_create(student_id=student, defaults={"year": year})
    return [n for n in numbers if n not in found]


def workbook(found):
    """Excel: a sheet with the outcomes and one with their parts, a row for every student."""
    book, target = Workbook(), Decimal(po_target())
    ink, band = Font(name="Arial", size=11), PatternFill("solid", fgColor="F4F5F7")
    whole = [(f"{o['po'].code} {o['name']}".strip(), i, None) for i, o in enumerate(found["outcomes"])]
    parts = [(f"{o['po'].code}.{p['part'].code} {p['text']}" if len(o["parts"]) > 1 else f"{o['po'].code} {o['name']}".strip(), i, j)
             for i, o in enumerate(found["outcomes"]) for j, p in enumerate(o["parts"])]
    for sheet, title, columns in ((book.active, _("Outcomes"), whole), (book.create_sheet(), _("Parts"), parts)):
        sheet.title = title
        heads = [_("Number"), _("Name")] + [text for text, _i, _j in columns]
        for c, text in enumerate(heads, 1):
            cell = sheet.cell(1, c, text)
            cell.font, cell.fill, cell.alignment = Font(name="Arial", size=11, bold=True), band, Alignment(wrap_text=True, vertical="top", horizontal="left" if c < 3 else "center")
            sheet.column_dimensions[get_column_letter(c)].width = 24 if c < 3 else 16
        sheet.row_dimensions[1].height = 64
        for r, line in enumerate(found["students"], 2):
            for c, text in enumerate((line["student"].username, line["name"]), 1):
                cell = sheet.cell(r, c)
                cell.value, cell.data_type, cell.font = text, "s", ink  # a name never becomes a formula
            for c, (_text, i, j) in enumerate(columns, 3):
                score = line["cells"][i]["score"] if j is None else line["cells"][i]["parts"][j]
                if score is not None:
                    cell = sheet.cell(r, c, float(score))
                    cell.number_format, cell.alignment = "0.0", Alignment(horizontal="center")
                    low = line["cells"][i]["low"] if j is None else score < target
                    cell.font = Font(name="Arial", size=11, bold=low, color="C21F32" if low else "0D1117")
        sheet.freeze_panes = "C2"
        sheet.cell(len(found["students"]) + 3, 1, _("Out of 100. Red: below %(target)s, the department's target, in the outcome or one of its parts. Empty: no result yet.") % {"target": po_target()}).font = ink
    out = BytesIO()
    book.save(out)
    return out.getvalue()
