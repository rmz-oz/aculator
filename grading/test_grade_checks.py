"""What the import preview points at: valid numbers that look wrong (decision 0015)."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from .grade_checks import check_scores
from .models import Assessment, Course, CourseOffering, Enrollment, Grade, Term


class GradeCheckTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        term = Term.objects.create(year=2026, season=Term.Season.FALL)
        course = Course.objects.create(code="CHK101", name="Checks", ects=5)
        offering = CourseOffering.objects.create(course=course, term=term, ects=5)
        cls.midterm = Assessment.objects.create(offering=offering, name="Midterm", max_score=Decimal(100))
        cls.final = Assessment.objects.create(offering=offering, name="Final", max_score=Decimal(100))
        cls.enrollments = [
            Enrollment.objects.create(offering=offering, student=get_user_model().objects.create_user(f"s{i:02}"))
            for i in range(20)
        ]
        # 47 to 85, not in student number order.
        cls.usual = [Decimal(47 + 2 * (i * 7 % 20)) for i in range(20)]
        for enrollment, score in zip(cls.enrollments, cls.usual, strict=True):
            Grade.objects.create(enrollment=enrollment, assessment=cls.midterm, score=score)

    def check(self, scores):
        return check_scores(self.final, list(zip(self.enrollments, scores, strict=False)))

    def final_scores(self):
        return [s + (3 if i % 2 else -4) for i, s in enumerate(self.usual)]

    def test_an_ordinary_list_is_quiet(self):
        self.assertEqual(self.check(self.final_scores()), [])

    def test_out_of_20_even_with_one_exception(self):
        scores = [s / 5 for s in self.usual]
        scores[3] = Decimal(75)
        (warning,) = self.check(scores)
        self.assertEqual(warning.kind, "scale")
        self.assertIn("out of 20?", warning.text)

    def test_the_midterm_list_again(self):
        (warning,) = self.check(self.usual)
        self.assertEqual(warning.kind, "same")

    def test_a_column_sorted_on_its_own(self):
        (warning,) = self.check(sorted(self.final_scores()))
        self.assertEqual(warning.kind, "sorted")

    def test_swapped_digits_a_slipped_point_and_a_zero(self):
        scores = self.final_scores()
        high = [i for i, s in enumerate(scores) if s >= 72]
        a, b, c = high[:3]
        scores[a] = Decimal(str(int(scores[a]))[::-1]) if int(scores[a]) % 10 < 5 else Decimal(28)
        scores[b] = scores[b] / 10
        scores[c] = Decimal(0)
        (warning,) = self.check(scores)
        self.assertEqual(warning.kind, "far")
        text = " ".join(warning.students)
        self.assertIn(f"s{a:02}", text)
        self.assertIn(f"Is it {self.final_scores()[b]}?", text)
        self.assertIn("Was the student absent?", text)

    def test_a_small_class_is_not_judged(self):
        self.assertEqual(self.check([Decimal(3)] * 9), [])
