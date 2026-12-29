"""A class list in Excel or CSV: finding the students in it and enrolling them.

It is read here and never leaves the server. Only numbers and names are taken; an e-mail address is left out,
because signing in by e-mail must not depend on a list somebody dropped on a page.
"""

import csv
import re
from contextlib import suppress
from io import BytesIO, StringIO
from zipfile import BadZipFile, ZipFile

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .access import STUDENT, role_of
from .models import Enrollment

ROWS, COLUMNS = 600, 40
# What a damaged workbook or list raises, a SyntaxError for broken XML among them.
DAMAGED = (ValueError, LookupError, OSError, TypeError, AttributeError, SyntaxError, EOFError, csv.Error, BadZipFile, InvalidFileException)
UNPACKED = 40 * 1024 * 1024  # a workbook is a zip: a small file can open into more than the server has
NUMBER = re.compile(r"\d{6,15}|fake_student_\d{4}")
FAKE = re.compile(r"fake_student_\d{4}")
CODE = re.compile(r"(?<![A-Za-z])([A-Za-z]{3})[\s_-]?(\d{3})(?!\d)")
FIRST = {"name", "first name", "given name", "ad", "adı", "isim"}
LAST = {"surname", "last name", "family name", "soyad", "soyadı"}
WHOLE = {"full name", "name surname", "student name", "student", "ad soyad", "adı soyadı", "öğrenci adı", "öğrenci", "öğrenci adı soyadı"}


def _cell(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value if value is not None else "").split())


def open_workbook(data, **options):
    with ZipFile(BytesIO(data)) as box:
        if sum(part.file_size for part in box.infolist()) > UNPACKED:
            raise ValueError("the workbook opens into too much")
    return load_workbook(BytesIO(data), data_only=True, **options)


def _table(data, ending):
    if ending == ".csv":
        for encoding in ("utf-8-sig", "cp1254"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            return []
        first = text.splitlines()[0] if text.splitlines() else ""
        rows = csv.reader(StringIO(text), delimiter=max(",;\t", key=first.count))
    else:
        rows = open_workbook(data, read_only=True).worksheets[0].iter_rows(values_only=True, max_row=ROWS, max_col=COLUMNS)
    return [[_cell(value) for value in row[:COLUMNS]] for _n, row in zip(range(ROWS), rows)]


def read(data, ending):
    """[{"number", "first", "last"}] or [] when it is not a class list."""
    try:
        table = _table(data, ending)
    except DAMAGED:
        return []
    width = max(map(len, table), default=0)
    table = [row + [""] * (width - len(row)) for row in table]
    fits = [sum(bool(NUMBER.fullmatch(row[c])) for row in table) for c in range(width)]
    if not fits or not max(fits):
        return []
    number = fits.index(max(fits))
    start = next(i for i, row in enumerate(table) if NUMBER.fullmatch(row[number]))
    heads = [row for row in table[:start] if any(cell.casefold() in FIRST | LAST | WHOLE for cell in row)]
    if not heads:
        return []
    names = [cell.casefold() for cell in heads[-1]]
    last = next((i for i, n in enumerate(names) if n in LAST), None)
    first = next((i for i, n in enumerate(names) if n in WHOLE), None) if last is None else None
    if first is None:
        first = next((i for i, n in enumerate(names) if n in FIRST), None)
    found = {}
    for row in table[start:]:
        if not NUMBER.fullmatch(row[number]) or first is None or not row[first]:
            continue
        given, family = (row[first], row[last]) if last is not None else (row[first].rpartition(" ")[0] or row[first], row[first].rpartition(" ")[2] if " " in row[first] else "")
        found.setdefault(row[number], {"number": row[number], "first": given[:150], "last": family[:150]})
    return list(found.values())


def course_code(name, data=b"", ending=""):
    """The course code in the file's name, or in the first lines of a list."""
    texts = [name]
    if ending in (".xlsx", ".csv"):
        with suppress(*DAMAGED):
            texts += [cell for row in _table(data, ending)[:6] for cell in row]
    return next((f"{m[1]}{m[2]}".upper() for text in texts if (m := CODE.search(text))), "")


def refused(rows):
    """With the open demo sign-in anyone can look at the students, so only made-up ones may be added."""
    return settings.DEMO and any(not FAKE.fullmatch(row["number"]) for row in rows)


def compare(offering, rows):
    """{"new": [rows], "there": n, "other": n}: who would be added, who is in the class, and numbers of no student's account."""
    there = set(offering.enrollments.values_list("student__username", flat=True))
    accounts = {u.username: u for u in get_user_model().objects.filter(username__in=[row["number"] for row in rows]).prefetch_related("groups")}
    fresh = [row for row in rows if row["number"] not in there]
    other = [row for row in fresh if row["number"] in accounts and role_of(accounts[row["number"]]) not in (STUDENT, None)]
    return {"new": [row for row in fresh if row not in other], "there": len(rows) - len(fresh), "other": len(other)}


@transaction.atomic
def enroll(offering, rows):
    """Add the students of the list who are not in the class yet; one without an account gets one that cannot sign in with a password."""
    User, group = get_user_model(), Group.objects.get_or_create(name=STUDENT)[0]
    new = compare(offering, rows)["new"]
    for row in new:
        student, created = User.objects.get_or_create(username=row["number"], defaults={"first_name": row["first"], "last_name": row["last"]})
        if created:
            student.set_unusable_password()
            student.save(update_fields=["password"])
        student.groups.add(group)
        Enrollment.objects.get_or_create(offering=offering, student=student)
    return len(new)
