from decimal import Decimal

from django.core import mail
from django.db import transaction
from django.test import TestCase, override_settings

from .models import Grade
from .test_department import DepartmentOverviewTests
from .weak_po import crossings


class WeakPOTests(TestCase):
    setUpTestData = classmethod(DepartmentOverviewTests.setUpTestData.__func__)

    def test_crossings(self):
        self.assertEqual(crossings({"A": 70, "B": 60, "C": 80},
                                   {"A": 69, "B": 50, "C": 70, "D": 40}, 70), {"A": (70, 69)})

    @override_settings(WEAK_PO_EMAIL=True)
    def test_grade_change_notifies_staff_once(self):
        for user in (self.head, self.teacher):
            user.email = f"{user.username}@example.com"
            user.save()
        from django.db import connection

        connection.run_on_commit.clear()
        grades = Grade.objects.filter(enrollment__offering__course__code="OKAY")
        for score in (60, 50):
            with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
                for grade in grades:
                    grade.score = Decimal(score)
                    grade.save()
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["head@example.com", "teacher@example.com"])
        self.assertTrue(all("PO2" in m.subject for m in mail.outbox))
