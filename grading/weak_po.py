"""Notify staff when an anonymous department PO mean crosses below target."""

import logging
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage
from django.db import connections
from django.db.models import Q

from .access import HEAD, INSTRUCTOR
from .services import DEPARTMENT_MIN_STUDENTS, display

logger = logging.getLogger(__name__)


def snapshot(using):
    with connections[using].cursor() as cursor:
        cursor.execute(
            """SELECT po.code, d.score FROM department_po_means d
            JOIN grading_programoutcome po ON po.id = d.program_outcome_id
            WHERE d.students >= %s""",
            [DEPARTMENT_MIN_STUDENTS],
        )
        return {code: display(score) for code, score in cursor.fetchall()}


def crossings(before, after, target):
    return {code: (before[code], score) for code, score in after.items()
            if score is not None and before.get(code) is not None and before[code] >= target > score}


def send(before, after, using="default"):
    """Send one alert per crossing and distinct eligible email address."""
    for code, (old, new) in crossings(before, after, Decimal(settings.PO_TARGET)).items():
        try:
            users = get_user_model().objects.using(using).filter(is_active=True).exclude(email="")
            recipients = users.filter(
                Q(groups__name=HEAD) | Q(is_superuser=True) |
                Q(groups__name=INSTRUCTOR,
                  teaching__learning_outcomes__po_weights__component__program_outcome__code=code)
            ).values_list("email", flat=True).distinct()
            subject = f"{code}: below target / hedefin altında"
            body = (
                f"Department outcome {code} fell from {old} to {new} (target: {settings.PO_TARGET}).\n"
                f"Bölüm çıktısı {code}, {old} puandan {new} puana düştü (hedef: {settings.PO_TARGET})."
            )
            for email in recipients:
                try:
                    EmailMessage(subject, body, None, [email]).send()
                except Exception:
                    logger.exception("Weak PO email failed for %s", code)
        except Exception:
            logger.exception("Weak PO notification failed for %s", code)
