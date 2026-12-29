"""The import files of docs/demo_files, built from the demo data (#107).

They name the students of CSE304 2026 Fall, so they go stale whenever the
demo data changes who takes that course. `manage.py demo_files` writes them
again and `manage.py demo_files --check` fails if the committed ones differ.
"""

import random
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction

from . import weak_po
from .demo_scenarios import CURRENT_TERM
from .grade_import import parse_grade_files
from .materialized_views import refresh_materialized_views
from .models import Assessment, Enrollment, Grade
from .target import po_target

COURSE = "CSE304"
FOLDER = Path(settings.BASE_DIR) / "docs" / "demo_files"
# Not about students: a workbook saved with a .csv name. Kept as it is.
FIXED = ("07_xlsx_renamed.csv",)
TENTH = Decimal("0.1")


def _comma(score):
    return str(score).replace(".", ",")


def _lines(rows, sep=",", comma=False, header="student_number,score"):
    out = [header.replace(",", sep)]
    out += [f"{number}{sep}{_comma(score) if comma and isinstance(score, Decimal) else score}" for number, score in rows]
    return "\n".join(out) + "\n"


def students(seed=42):
    """(student number, full name, final score) for every student of the course, by number.

    The final follows the student's midterm with some noise, so a file looks
    like a real class: the good ones stay good.
    """
    year, season = CURRENT_TERM
    enrollments = (
        Enrollment.objects.filter(offering__course__code=COURSE, offering__term__year=year, offering__term__season=season)
        .select_related("student")
        .order_by("student__username")
    )
    midterm = dict(
        Grade.objects.filter(enrollment__in=enrollments, assessment__name="Midterm").values_list(
            "enrollment__student__username", "score",
        )
    )
    out = []
    for enrollment in enrollments:
        user = enrollment.student
        rng = random.Random(f"{seed}:demo_files:{user.username}")
        base = float(midterm.get(user.username, rng.uniform(55, 90)))
        score = Decimal(str(min(98.0, max(20.0, base + rng.gauss(2, 8))))).quantize(TENTH, ROUND_HALF_UP)
        out.append((user.username, user.get_full_name(), score))
    return out


def build(seed=42):
    """File name -> bytes, for every file but the ones in FIXED."""
    roster = students(seed)
    rows = [(number, score) for number, _name, score in roster]
    n = len(rows)
    if n < 20:
        raise ValueError(f"{COURSE} {CURRENT_TERM} has {n} students; the files need at least 20.")

    def replaced(changes):
        return [(number, changes.get(i, score)) for i, (number, score) in enumerate(rows)]

    out = {}
    missing = {n // 5, (3 * n) // 4}
    out["01_final_ok_two_missing.csv"] = _lines(
        [row for i, row in enumerate(rows) if i not in missing], sep=";", comma=True,
    )
    out["02_out_of_range.csv"] = _lines(replaced({1: "850", 9: "105"}))
    out["03_absence_codes.csv"] = _lines(
        replaced({1: "G", 5: "GR", 11: "DZ", 17: "-"}), sep=";", comma=True,
    )
    out["04_excel_trailing_columns.csv"] = (
        _lines([(number, f"{_comma(score)};;") for number, score in rows], sep=";", header="student_number,score;;")
        + ";;;\n;;;\n"
    )
    optical = ["Öğrenci No\tAd Soyad\tDoğru\tYanlış\tNot"]
    for number, name, score in roster:
        right = int((score / 4).quantize(Decimal(1), ROUND_HALF_UP))
        optical.append(f"{number}\t{name}\t{right}\t{25 - right}\t{_comma(score)}")
    out["05_optical_reader.csv"] = "\n".join(optical) + "\n"
    mean = (sum(score for _n, score in rows) / n).quantize(TENTH, ROUND_HALF_UP)
    out["06_windows_1254.csv"] = (_lines(rows, sep=";", comma=True) + f"Sınıf ortalaması;{_comma(mean)}\n").encode("cp1254")
    out["08_decimal_comma_in_comma_file.csv"] = _lines([(number, f'"{_comma(score)}"') for number, score in rows])
    out["09_formula_decimals.csv"] = _lines([(number, f"{score + Decimal(1) / 3:.6f}") for number, score in rows])
    half = n // 2
    out["10_duplicate_student_a.csv"] = _lines(rows[: half + 2])
    out["10_duplicate_student_b.csv"] = _lines(rows[half:])
    out["11_final_list_for_midterm.csv"] = _lines(rows)
    # The same Final graded out of 20: every check passes, one PO falls under target.
    out["12_final_out_of_20.csv"] = _lines([(number, (score / 5 * 2).quantize(Decimal(1), ROUND_HALF_UP) / 2)
                                            for number, score in rows])
    return {name: data if isinstance(data, bytes) else data.encode() for name, data in out.items()}


def assessment(name):
    year, season = CURRENT_TERM
    return Assessment.objects.get(
        offering__course__code=COURSE, offering__term__year=year, offering__term__season=season, name=name,
    )


# What each file must do, as docs/demo_scenarios.md tells the presenter.
REFUSED = {
    ("02_out_of_range.csv",): "between 0 and",
    ("03_absence_codes.csv",): "must be a number",
    ("04_excel_trailing_columns.csv",): "trailing empty columns",
    ("06_windows_1254.csv",): "not UTF-8",
    ("07_xlsx_renamed.csv",): "Excel workbook",
    ("08_decimal_comma_in_comma_file.csv",): "decimal comma",
    ("09_formula_decimals.csv",): "two decimal places",
    ("10_duplicate_student_a.csv", "10_duplicate_student_b.csv"): "appears again",
}


def _parse(assessment_name, *names):
    target = assessment(assessment_name)
    enrollments = {e.student.username: e for e in target.offering.enrollments.select_related("student")}
    files = [SimpleUploadedFile(name, (FOLDER / name).read_bytes()) for name in names]
    return target, enrollments, parse_grade_files(files, target, enrollments)


class _Undo(Exception):
    pass


def _weak_po_after(name):
    """The POs that importing the file into the Final would pull under target. Saves nothing."""
    final, _enrollments, parsed = _parse("Final", name)
    before = weak_po.snapshot("default")
    crossed = {}
    try:
        with transaction.atomic():
            Grade.objects.bulk_create(
                Grade(enrollment=enrollment, assessment=final, term_id=final.offering.term_id, score=score)
                for enrollment, score in parsed.rows
            )
            refresh_materialized_views()
            crossed = weak_po.crossings(before, weak_po.snapshot("default"), Decimal(po_target()))
            raise _Undo
    except _Undo:
        pass
    refresh_materialized_views()
    return crossed


def problems(seed=42):
    """Every way the committed files fail the demo, or [] when they are ready."""
    found = []
    files = build(seed)
    stale = [name for name, data in files.items() if not (FOLDER / name).is_file() or (FOLDER / name).read_bytes() != data]
    if stale:
        return [f"Out of date: {', '.join(stale)}. Run `manage.py demo_files` on a fresh `manage.py demo_data`."]

    final, enrollments, good = _parse("Final", "01_final_ok_two_missing.csv")
    if good.errors or len(enrollments) - len(good.rows) != 2:
        found.append(f"01 should save all but two students: {len(good.rows)} of {len(enrollments)}, {good.errors[:2]}")
    if Grade.objects.filter(assessment=final).exists():
        found.append("The Final must have no grades yet, so the demo can import it.")

    _final, _enrollments, optical = _parse("Final", "05_optical_reader.csv")
    if optical.errors or len(optical.rows) != len(enrollments):
        found.append(f"05 should read every student from the optical reader list: {len(optical.rows)}, {optical.errors[:2]}")

    for names, reason in REFUSED.items():
        errors = [str(error) for error in _parse("Final", *names)[2].errors]
        if not errors or not all(reason in error for error in errors):
            found.append(f"{names[0]} should be refused with \"{reason}\": {errors[:2]}")

    crossed = _weak_po_after("12_final_out_of_20.csv")
    if not crossed:
        found.append("12 should pull a PO under target, so the demo shows the weak PO email (#19).")

    midterm, _enrollments, overwrite = _parse("Midterm", "11_final_list_for_midterm.csv")
    graded = Grade.objects.filter(assessment=midterm).count()
    if overwrite.errors or graded < 20:
        found.append(f"11 should overwrite the {graded} midterm grades: {overwrite.errors[:2]}")
    return found
