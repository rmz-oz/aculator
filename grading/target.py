"""The score an outcome should reach. The department chooses it: the newest DepartmentTarget, or settings.PO_TARGET before the first."""

from itertools import zip_longest

from django.conf import settings
from django.utils import timezone

from .models import DepartmentTarget


def po_target():
    value = DepartmentTarget.objects.order_by("-changed_at", "-pk").values_list("value", flat=True).first()
    return settings.PO_TARGET if value is None else str(value)


def target_history():
    """The changes, newest first, each with the number it replaced."""
    rows = list(DepartmentTarget.objects.select_related("changed_by").order_by("-changed_at", "-pk"))
    for row, older in zip_longest(rows, rows[1:]):
        row.before = older.value if older else settings.PO_TARGET
    return rows


def set_target(value, user, reason=""):
    """Keeps the change; choosing the number in force changes nothing."""
    if str(value) != po_target():
        DepartmentTarget.objects.create(value=value, changed_by=user, reason=reason.strip()[:500], changed_at=timezone.now())
