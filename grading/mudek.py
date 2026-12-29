"""What MÜDEK asks of the program outcomes, beside what this department has.

The rules are from MÜDEK's own documents, read on CHECKED; when a new version comes out, change them here. MÜDEK's
report template 3.2 (1 December 2026) says for the first time how the outcomes must not be measured. Every rule here
is answered with the department's own numbers, also where the answer is that aculator itself does not do it yet.
"""

import re
from datetime import date
from decimal import Decimal

from django.urls import reverse
from django.utils.formats import number_format
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from .models import Term
from .services import SEASON_ORDER, display
from .target import po_target

CHECKED = date(2026, 12, 29)
CRITERIA = "https://www.mudek.org.tr/doc/tr/MUDEK-Degerlendirme_Olcutleri_(3.1-05.12.2025).pdf"
REPORT = "https://www.mudek.org.tr/doc/tr/Ozdegerlendirme_Raporu_(3.2_01.12.2026).pdf"
DOCUMENTS = "https://www.mudek.org.tr/tr/belge/doc.shtm"

# Our outcomes cover MÜDEK's eleven, in another order.
OFFICIAL = {"PO1": 1, "PO2": 2, "PO3": 3, "PO4": 4, "PO5": 5, "PO6": 8, "PO7": 9, "PO8": 11, "PO9": 7, "PO10": 10, "PO11": 6}
SKILLS = ("PO6", "PO7")  # teamwork and communication: seen in a project or a talk, not in an exam question
PRACTICE = re.compile("assignment|homework|project|lab|report|presentation|ödev|proje|rapor|sunum", re.IGNORECASE)


def news():
    """What changed, newest first: [{"day", "title", "text", "url"}]."""
    return [
        {"day": date(2026, 12, 1), "title": _("New report template, version 3.2"), "url": REPORT,
         "text": _("Section 3.2.2 now has eleven points on how outcomes are measured.")},
        {"day": date(2025, 12, 5), "title": _("New criteria, version 3.1"), "url": CRITERIA,
         "text": _("From the 2027-2028 evaluations on, every general evaluation uses them.")},
    ]


def _years(rows, covered):
    """[(row, mean of years 1 and 2, mean of years 3 and 4)] by the first digit of the course number."""
    out = []
    for row in rows:
        early, late = [], []
        for c in covered.get(row["po"].pk, []):
            digits = "".join(ch for ch in c["offering"].course.code if ch.isdigit())
            if digits:
                (early if digits[0] in "12" else late).append(c["mean"])
        out.append((row, display(sum(early) / len(early)) if early else None, display(sum(late) / len(late)) if late else None))
    return out


def _parts_said(split):
    """The answer to clause 3.2.2.1: which outcomes have a result for every part."""
    whole = [o["po"].code for o in split if not o["split"]]
    empty = [f"{o['po'].code}.{p['code']}" for o in split for p in o["missing"]]
    done = [o["po"].code for o in split if o["split"]]
    return " ".join(filter(None, [
        done and _("Scored part by part: %(what)s.") % {"what": ", ".join(done)},
        whole and _("Still scored as a whole: %(what)s.") % {"what": ", ".join(whole)},
        empty and _("Parts without a result: %(what)s.") % {"what": ", ".join(empty)},
    ])), bool(done) and not whole and not empty


def _class_said(class_of):
    """The answer to clause 3.3.3: is there a list, and does everybody on it have a result for everything."""
    n = len(class_of["students"])
    if not class_of["saved"]:
        return _("The list of the graduating class is not saved yet."), False
    return ngettext("The class of %(year)s has %(n)s student, %(done)s with a result for every part.", "The class of %(year)s has %(n)s students, %(done)s with a result for every part.", n) % {
        "year": class_of["year"], "n": n, "done": class_of["complete"]}, class_of["complete"] == n


def rules(found, trails):
    """[{"key", "clause", "title", "rule", "here", "ready", "url", "do"}]: a rule in a sentence and the department's answer to it."""
    rows, covered, target = found["rows"], found["covered"], Decimal(po_target())
    electives = {}
    for row in rows:
        for c in covered.get(row["po"].pk, []):
            if c["offering"].course.is_elective:
                electives.setdefault(c["offering"].course.code, []).append(row["po"].code)
    only_early = [row["po"].code for row, _early, late in _years(rows, covered) if late is None and covered.get(row["po"].pk)]
    works, asked, exams_only = 0, 0, {}
    seen = set()
    for row in trails:
        for course in row["courses"]:
            names = {w["name"] for lo in course["los"] for w in lo["works"]}
            if row["po"].code in SKILLS and names and not any(PRACTICE.search(name) for name in names):
                exams_only.setdefault(row["po"].code, []).append(course["offering"].course.code)
            for lo in course["los"]:
                for work in lo["works"]:
                    if (key := (course["offering"].pk, work["name"])) not in seen:
                        seen.add(key)
                        works, asked = works + 1, asked + bool(work["questions"])
    hidden = [(row, late) for row, early, late in _years(rows, covered) if early is not None and late is not None and late < target <= early]
    terms = Term.objects.filter(offerings__assessments__grades__isnull=False).distinct()
    first = min(terms, key=lambda t: (t.year, SEASON_ORDER[t.season]), default=None)
    last = max(terms, key=lambda t: (t.year, SEASON_ORDER[t.season]), default=None)
    compared = [x for x in found["loop"] if x["moved"]]
    listed = [
        ("grades", "3.2.2.4", _("Not from course grades"), _("The level of an outcome must not rest on course grades or surveys. It must come from the work itself, such as an exam question."),
         ngettext("%(asked)s of %(n)s graded piece of work has marks per question here.", "%(asked)s of %(n)s graded pieces of work have marks per question here.", works) % {"asked": asked, "n": works}
         + ("" if works and asked == works else " " + _("The others count with their total, linked to learning outcomes. Marks per question make the evidence stronger.")), bool(works) and asked == works, "", ""),
        ("electives", "3.2.2.6", _("Not from electives"), _("Work of graduating students in electives is not evidence, except in a restricted pool where every course measures the same parts in the same way."),
         _("%(what)s is an elective and counts in the averages here. Leave it out of the file.") % {"what": ", ".join(f"{course} ({', '.join(codes)})" for course, codes in electives.items())}
         if electives else _("No elective stands behind an outcome."), not electives, "", ""),
        ("years", "3.2.2.9", _("Early years must not hide the last ones"), _("Good results of the first years must not cover weak ones near graduation."),
         " ".join(filter(None, [
             hidden and _("Years 1 and 2 reach the target, years 3 and 4 do not: %(what)s.") % {"what": ", ".join(f"{row['po'].code} ({number_format(late, 1)})" for row, late in hidden)},
             only_early and _("No result in years 3 and 4: %(what)s.") % {"what": ", ".join(only_early)},
         ])) or _("No outcome reaches the target in the first two years and misses it in the last two."), not hidden and not only_early, "#years", _("Compare the years")),
        ("skills", "3.2.2.8", _("Skills need more than exam questions"), _("Teamwork and communication are seen in a project, a report or a talk, not in an exam."),
         _("Measured by exams alone: %(what)s.") % {"what": "; ".join(_("%(code)s in %(courses)s") % {"code": code, "courses": ", ".join(courses)} for code, courses in exams_only.items())}
         if exams_only else _("Every course that measures these outcomes uses a project or homework too."), not exams_only, "#questions", _("See the evidence")),
        ("parts", "3.2.2.1", _("Every part of an outcome on its own"), _("An outcome has parts, and each part needs its own result."),
         *_parts_said(found["split"]), "#parts", _("See the parts")),
        ("students", "3.3.3", _("Every graduating student"), _("The level of each outcome has to be shown for every student about to graduate, not as a class mean."),
         *_class_said(found["class_of"]), "#class", _("See the class")),
        ("records", "3.3.5", _("Three years of records"), _("Student work and results of at least three years back, with evaluation reports approved by the boards."),
         _("Marks here go from %(first)s to %(last)s. The approved reports are not kept in aculator.") % {"first": first, "last": last} if first else _("There are no marks yet."), False, "", ""),
        ("loop", "4.2", _("The loop closed at least once"), _("Measured, improved, and measured again: at least one full round, in writing."),
         _("%(n)s written, %(done)s with a new result since.") % {"n": ngettext("%(n)s action", "%(n)s actions", len(found["loop"])) % {"n": len(found["loop"])}, "done": len(compared)}, bool(compared), "#loop", _("See the actions")),
        ("file", "3.3.4", _("The evidence file by 8 July"), _("Student work, results and documents for every outcome go into MÜDEK's document room by 8 July of the application year."),
         _("The accreditation file has the results, the courses and the actions. Samples of student work are yours to add."), False, reverse("accreditation"), _("Open the accreditation file")),
    ]
    # What aculator does not hold is not a fault of the department: somebody prepares it.
    return [{"by_hand": line[0] in ("records", "file"), "where": _("criteria") if line[1] == "4.2" else _("report template")} | dict(zip(("key", "clause", "title", "rule", "here", "ready", "url", "do"), line, strict=True)) for line in listed]


def years(found):
    """The outcomes with the means of the two halves of the programme side by side."""
    target = Decimal(po_target())
    return [{"code": row["po"].code, "name": row["name"], "early": early, "late": late, "early_low": early is not None and early < target, "late_low": late is not None and late < target}
            for row, early, late in _years(found["rows"], found["covered"]) if early is not None or late is not None]


def facts(listed):
    """For Ada: the rules and our answers."""
    return {"newest": [f"{n['day']:%Y-%m-%d} {n['title']}: {n['text']}" for n in news()], "checked_on": CHECKED.isoformat(), "source": "MÜDEK report template 3.2 of 1 December 2026 and criteria 3.1 of 5 December 2025",
            "criteria_3_1_compulsory": "for all general evaluations from 2027-2028", "report_due": "8 July of the application year; the calendar of a year may give another day",
            "score_threshold": f"MÜDEK publishes no number; {po_target()} is the department's own target",
            "rules": [{"clause": r["clause"], "rule": r["rule"], "here": r["here"], "in_order": r["ready"], "prepared_outside_aculator": r["by_hand"]} for r in listed]}
