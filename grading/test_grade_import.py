import re
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import psycopg
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import OperationalError, connection
from django.test import TransactionTestCase
from django.urls import reverse

from . import views
from .access import HEAD, INSTRUCTOR, STUDENT
from .models import Assessment, Course, CourseOffering, Enrollment, Grade, GradeChange, Term

D = Decimal
HEADER = b"student_number,score\n"


def csv_file(content, name="grades.csv"):
    return SimpleUploadedFile(name, content, content_type="text/csv")


# TransactionTestCase, not TestCase: the view sets the isolation level, which
# PostgreSQL only allows as the first statement of a real transaction.
class GradeImportTests(TransactionTestCase):
    def setUp(self):
        term = Term.objects.create(year=2026, season=Term.Season.FALL)
        course = Course.objects.create(code="CSE101", name="Programming", ects=6)
        self.offering = CourseOffering.objects.create(course=course, term=term)
        self.assessment = Assessment.objects.create(offering=self.offering, name="Final", max_score=D(50))
        self.url = reverse("grade_import", args=[self.assessment.pk])

        self.users = get_user_model().objects
        self.instructor = self.make_user("teacher", INSTRUCTOR)
        self.offering.instructors.add(self.instructor)
        self.enrollments = [
            Enrollment.objects.create(offering=self.offering, student=self.make_user(f"2023000{i}", STUDENT))
            for i in range(1, 4)
        ]
        self.client.force_login(self.instructor)

    def test_alms_confirm_rolls_back_all_assessments_on_save_error(self):
        second = Assessment.objects.create(
            offering=self.offering,
            name="Project",
            max_score=D("50"),
        )
        items = [
            {
                "id": item_id,
                "name": name,
                "max_score": "50",
                "grades": [{"student_number": "20230001", "score": "35"}],
            }
            for item_id, name in [("410", "ALMS Final"), ("411", "ALMS Project")]
        ]
        url = reverse("alms_grade_import", args=[self.offering.pk])

        with (
            self.settings(ALMS_GRADEBOOK_LOADER="grading.alms.load_gradebook"),
            patch("grading.views.import_string", return_value=lambda offering: items),
        ):
            preview = self.client.post(url, {
                "action": "preview",
                "item_410": str(self.assessment.pk),
                "item_411": str(second.pk),
            })

        self.assertEqual(preview.status_code, 200)
        token = preview.context["preview_token"]
        self.assertIsNotNone(token)
        grades = Grade.objects.filter(assessment__in=[self.assessment, second])
        self.assertFalse(grades.exists())

        save_scores = views._save_scores

        def fail_on_second_assessment(assessment, scores):
            if assessment.pk == second.pk:
                self.assertTrue(grades.filter(assessment=self.assessment).exists())
                raise RuntimeError("Second assessment failed")
            save_scores(assessment, scores)

        with (
            patch("grading.views._save_scores", side_effect=fail_on_second_assessment) as save,
            self.assertRaisesMessage(RuntimeError, "Second assessment failed"),
        ):
            self.client.post(url, {"action": "confirm", "preview_token": token})

        self.assertEqual(save.call_count, 2)
        self.assertFalse(grades.exists())

    def test_alms_preview_shows_changes_without_writing_until_confirmed(self):
        Grade.objects.create(
            assessment=self.assessment,
            enrollment=self.enrollments[0],
            score=D("20"),
        )
        items = [{
            "id": "410",
            "name": "ALMS Final",
            "max_score": "50",
            "grades": [
                {"student_number": "20230001", "score": "35"},
                {"student_number": "20230002", "score": "40"},
                {"student_number": "20239999", "score": "28"},
            ],
        }]
        url = reverse("alms_grade_import", args=[self.offering.pk])

        with (
            self.settings(ALMS_GRADEBOOK_LOADER="grading.alms.load_gradebook"),
            patch("grading.views.import_string", return_value=lambda offering: items),
        ):
            preview = self.client.post(url, {
                "action": "preview",
                "item_410": str(self.assessment.pk),
            })

        self.assertContains(preview, "New")
        self.assertContains(preview, "Changed")
        self.assertContains(preview, "Unmatched")
        self.assertEqual(
            list(self.assessment.term_grades().values_list("score", flat=True)),
            [D("20")],
        )

        response = self.client.post(url, {
            "action": "confirm",
            "preview_token": preview.context["preview_token"],
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            dict(self.assessment.term_grades().values_list("enrollment_id", "score")),
            {self.enrollments[0].pk: D("35"), self.enrollments[1].pk: D("40")},
        )

    def alms(self, items):
        """Serve these ALMS items to the import page, as if ALMS were set up."""
        return (
            self.settings(ALMS_GRADEBOOK_LOADER="grading.alms.load_gradebook"),
            patch("grading.views.import_string", return_value=lambda offering: items),
        )

    def test_report_shows_the_alms_button_only_when_alms_is_set_up(self):
        report = reverse("course_report", args=[self.offering.pk])
        with self.settings(ALMS_GRADEBOOK_LOADER=None):
            self.assertNotContains(self.client.get(report), "Import grades from ALMS")
        with self.settings(ALMS_GRADEBOOK_LOADER="grading.alms.load_gradebook"):
            self.assertContains(self.client.get(report), "Import grades from ALMS")

    def test_alms_preview_lists_only_rows_that_need_a_look(self):
        Grade.objects.create(assessment=self.assessment, enrollment=self.enrollments[0], score=D("35"))
        items = [
            {"id": "410", "name": "ALMS Final", "max_score": "50", "grades": [
                {"student_number": "20230001", "score": "35"},
                {"student_number": "20230002", "score": "40"},
                {"student_number": "20230003", "score": None},
            ]},
            {"id": "411", "name": "Attendance", "max_score": "10", "grades": [
                {"student_number": f"2023000{i}", "score": "10"} for i in range(1, 4)
            ]},
        ]
        url = reverse("alms_grade_import", args=[self.offering.pk])
        loader, fake = self.alms(items)
        with loader, fake:
            preview = self.client.post(url, {"action": "preview", "item_410": str(self.assessment.pk)})

        self.assertEqual([row["code"] for row in preview.context["rows"]], ["new"])
        self.assertEqual(preview.context["save_count"], 1)
        self.assertContains(preview, "1 grade is the same in ALMS")
        self.assertContains(preview, "1 student has no grade in ALMS")
        self.assertContains(preview, "Left unmatched: Attendance")

    def test_alms_confirm_twice_says_already_saved(self):
        items = [{"id": "410", "name": "ALMS Final", "max_score": "50", "grades": [
            {"student_number": "20230001", "score": "35"},
        ]}]
        url = reverse("alms_grade_import", args=[self.offering.pk])
        loader, fake = self.alms(items)
        with loader, fake:
            token = self.client.post(url, {"action": "preview", "item_410": str(self.assessment.pk)}).context[
                "preview_token"
            ]
        confirm = {"action": "confirm", "preview_token": token}

        self.assertContains(self.client.post(url, confirm), "1 grade saved")
        second = self.client.post(url, confirm)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.context["already_saved"])
        self.assertEqual(GradeChange.objects.count(), 1)

    def test_import_errors_explain_how_to_fix_the_file(self):
        Enrollment.objects.create(
            offering=self.offering,
            student=self.make_user("020230004", STUDENT),
        )
        demo_files = Path(__file__).resolve().parents[1] / "docs" / "demo_files"
        cases = [
            (
                "04_excel_trailing_columns.csv",
                (demo_files / "04_excel_trailing_columns.csv").read_bytes(),
                "The header has trailing empty columns.",
                "Delete the empty columns on the right",
            ),
            (
                "trailing-row.csv",
                HEADER + b"20230001,10,,\n",
                "line 2: This row has trailing empty columns.",
                "Remove the extra separators",
            ),
            (
                "tab-unknown.csv",
                "Numara\tSonuç\n20230001\t10\n".encode(),
                "This file is tab-separated.",
                "name them student_number and score",
            ),
            (
                "07_xlsx_renamed.csv",
                (demo_files / "07_xlsx_renamed.csv").read_bytes(),
                "This file is an Excel workbook.",
                "use Save As to export it",
            ),
            (
                "08_decimal_comma_in_comma_file.csv",
                (demo_files / "08_decimal_comma_in_comma_file.csv").read_bytes(),
                # The scores change when docs/demo_files is written again.
                "uses a decimal comma in a comma-separated CSV.",
                "Use a decimal point (",
            ),
            (
                "scientific.csv",
                HEADER + b"2.02E+07,10\n",
                "Student number 2.02E+07 is in scientific notation.",
                "enter the original student number from the class list",
            ),
            (
                "leading-zero.csv",
                HEADER + b"20230004,10\n",
                "Student number 20230004 is missing one or more leading zeros.",
                "Restore them from the class list",
            ),
            (
                "extra-leading-zero.csv",
                HEADER + b"0020230004,10\n",
                "0020230004 is not enrolled in this course.",
                "line 2",
            ),
    ]

        for name, content, cause, fix in cases:
            with self.subTest(name=name):
                response = self.upload(csv_file(content, name))
                self.assertContains(response, name)
                self.assertContains(response, cause)
                self.assertContains(response, fix)
                self.assertFalse(Grade.objects.exists())

    def test_paste_grid_shows_current_grade_for_each_student(self):
        Grade.objects.create(assessment=self.assessment, enrollment=self.enrollments[0], score=D("12.5"))
        students = self.client.get(self.url).context["paste_students"]
        self.assertEqual(students["20230001"]["current"], "12.5")
        self.assertEqual(students["20230002"]["current"], "")

    def test_pasted_grades_report_cell_errors_and_save_only_when_valid(self):
        rows = [
            {"student_number": "20230001", "score": "12,5"},
            {"student_number": "20230002", "score": "abc"},
        ]

        response = self.client.post(
            self.url, {"rows": rows}, content_type="application/json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["errors"], [{
            "row": 1,
            "field": "score",
            "message": "Score must be a number.",
        }])
        self.assertIsNone(self.grade(0))
        self.assertIsNone(self.grade(1))

        rows[1]["score"] = "0"
        response = self.client.post(
            self.url, {"rows": rows}, content_type="application/json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"saved_count": 2})
        pasted = GradeChange.objects.filter(grade_id=self.grade(0).pk).get()
        self.assertEqual(pasted.changed_by, self.instructor.username)
        self.assertEqual(self.grade(0).score, D("12.50"))
        self.assertEqual(self.grade(1).score, D("0.00"))

    def test_a_mark_somebody_changed_meanwhile_is_not_replaced_unseen(self):
        def save(score, seen):
            return self.client.post(self.url, {"rows": [{"student_number": "20230001", "score": score, "seen": seen}]},
                                    content_type="application/json")

        self.assertEqual(save("10", "").status_code, 200)
        self.assertEqual(self.client.get(self.url).context["paste_students"]["20230001"]["mark"], "10")
        stale = save("12", "")  # this page was opened before the 10 was there
        self.assertEqual(stale.status_code, 409)
        self.assertEqual((stale.json()["errors"][0]["mark"], stale.json()["errors"][0]["message"]), ("10", "Now 10"))
        self.assertEqual(self.grade(0).score, D(10))
        self.assertEqual(save("10,0", "").status_code, 200)  # both wrote the same
        self.assertEqual(save("12", "10").status_code, 200)
        self.assertEqual(self.grade(0).score, D(12))

    def test_absent_and_no_mark_from_the_grid(self):
        def save(**row):
            return self.client.post(self.url, {"rows": [{"student_number": "20230001", "score": "", **row}]}, content_type="application/json")

        self.assertEqual(save(score="10", seen="").status_code, 200)
        self.assertEqual(save(do="delete", seen="9").status_code, 409)  # not the mark the page showed
        self.assertEqual(save(do="absent", seen="10").json(), {"saved_count": 1})
        self.assertEqual((self.grade(0).status, self.grade(0).score), ("absent", D(0)))
        pk = self.grade(0).pk
        self.assertEqual(save(do="delete", seen="absent").json(), {"saved_count": 1})
        self.assertIsNone(self.grade(0))
        self.assertEqual(set(GradeChange.objects.filter(grade_id=pk).values_list("changed_by", flat=True)), {self.instructor.username})
        self.assertEqual(save(do="remove").status_code, 400)
        self.assertEqual(save(student_number="1", do="absent").status_code, 400)

    def make_user(self, username, role):
        user = self.users.create_user(username=username)
        user.groups.add(Group.objects.get_or_create(name=role)[0])
        return user

    def grade(self, index):
        return Grade.objects.filter(assessment=self.assessment, enrollment=self.enrollments[index]).first()

    def upload(self, *files, action="import"):
        return self.client.post(self.url, {"csv_file": list(files), "action": action})

    def preview(self, *files):
        response = self.upload(*files, action="preview")
        self.assertEqual(response.status_code, 200)
        return re.search(r'name="preview_token" value="([^"]+)"', response.content.decode()).group(1)

    def confirm(self, token, absent=()):
        return self.client.post(
            self.url, {"action": "confirm", "preview_token": token, "absent_students": list(absent)}
        )

    def test_optical_reader_list_is_read_as_it_is(self):
        fixture = Path(__file__).parent / "fixtures" / "optical_reader.csv"

        response = self.upload(csv_file(fixture.read_bytes(), fixture.name))

        self.assertContains(response, "3 grades saved")
        self.assertEqual(self.grade(0).score, D("45.00"))
        self.assertEqual(self.grade(1).score, D("35.00"))
        self.assertEqual(self.grade(2).score, D("42.50"))

    def test_turkish_column_names_in_other_layouts(self):
        files = {
            "semicolon.csv": "Öğrenci No;Not\n20230001;10,5\n".encode(),
            "capitals.csv": "ÖĞRENCİ NO\tAD SOYAD\tPUAN\n20230002\tANONIM\t20\n".encode(),
            "score-first.csv": "Puan,Ad Soyad,Öğrenci Numarası\n30,ANONIM,20230003\n".encode(),
        }
        for name, content in files.items():
            with self.subTest(name):
                self.assertContains(self.upload(csv_file(content, name)), "1 grade saved")
        self.assertEqual(
            [self.grade(i).score for i in range(3)], [D("10.50"), D("20.00"), D("30.00")]
        )

    def test_optical_reader_list_refused_when_columns_are_unclear(self):
        cases = {
            "two-scores.csv": ("Öğrenci No\tNot\tPuan\n20230001\t10\t12\n", "This file is tab-separated."),
            "short-row.csv": ("Öğrenci No\tAd Soyad\tNot\n20230001\tANONIM\n", "Expected 3 columns as in the header, found 2."),
            "extra-separators.csv": ("student_number;score;;\n20230001;10;;\n", "The header has trailing empty columns."),
        }
        for name, (content, message) in cases.items():
            with self.subTest(name):
                self.assertContains(self.upload(csv_file(content.encode(), name)), message)
        self.assertFalse(Grade.objects.filter(assessment=self.assessment).exists())

    def test_optical_reader_help_is_displayed(self):
        response = self.client.get(self.url)

        self.assertContains(response, 'id="optical-reader-help"')
        self.assertContains(response, "Optical reader lists")
        self.assertContains(response, "The Öğrenci No and Not columns are read")

    def test_import_saves_and_overwrites_grades(self):
        Grade.objects.create(
            assessment=self.assessment, enrollment=self.enrollments[0], status=Grade.Status.ABSENT, score=0
        )
        response = self.upload(csv_file(HEADER + b"20230001,40.5\n20230002,50\n"))

        self.assertContains(response, "2 grades saved")
        self.assertEqual((self.grade(0).status, self.grade(0).score), (Grade.Status.GRADED, D("40.50")))
        self.assertEqual(self.grade(1).score, D(50))
        self.assertIsNone(self.grade(2))

    def test_invalid_score_leaves_existing_grade_unchanged(self):
        Grade.objects.create(assessment=self.assessment, enrollment=self.enrollments[0], score=D("34.80"))
        response = self.upload(csv_file(HEADER + b"20230001,45\n20230002,abc\n", "broken.csv"))

        self.assertContains(response, "broken.csv, line 3: Score must be a number.")
        self.assertEqual(self.grade(0).score, D("34.80"))
        self.assertIsNone(self.grade(1))

    def test_only_instructors_of_the_offering_may_import(self):
        head = self.make_user("head", HEAD)
        superuser = get_user_model().objects.create_superuser("root", password=None)
        other = self.make_user("other-teacher", INSTRUCTOR)
        for user in (head, superuser, other, self.enrollments[0].student):
            self.client.force_login(user)
            with self.subTest(user=user.username):
                self.assertEqual(self.client.get(self.url).status_code, 404)
                self.assertEqual(self.upload(csv_file(HEADER + b"20230001,10\n")).status_code, 404)
        self.assertFalse(Grade.objects.exists())

    def test_head_who_teaches_the_offering_may_import(self):
        head = self.make_user("teaching-head", HEAD)
        self.offering.instructors.add(head)
        self.client.force_login(head)
        self.assertContains(self.upload(csv_file(HEADER + b"20230001,10\n")), "1 grade saved")

    def test_logged_out_user_is_sent_to_login(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}", fetch_redirect_response=False)
        self.assertFalse(Grade.objects.exists())


    def test_header_and_number_variants(self):
        files = [
            csv_file(b"\xef\xbb\xbfStudent_Number , SCORE\r\n20230001,40.000\r\n", "bom.csv"),
            csv_file(b"score;student_number\n12,5;20230002\n", "excel-tr.csv"),
            csv_file(b"student_number,score\n\n20230003, 7 \n\n", "blank-lines.csv"),
        ]
        self.assertContains(self.upload(*files), "3 grades saved")
        self.assertEqual([self.grade(i).score for i in range(3)], [D(40), D("12.5"), D(7)])

    def test_row_errors_are_all_reported_and_nothing_is_saved(self):
        cases = {
            b"20230001,50.01\n": "line 2: Score must be between 0 and 50.00.",
            b"20230001,-1\n": "line 2: Score must be between 0 and 50.00.",
            b"20230001,NaN\n": "line 2: Score must be between 0 and 50.00.",
            b"20230001,10.005\n": "line 2: Score can have at most two decimal places.",
            b"20239999,10\n": "line 2: 20239999 is not enrolled in this course.",
            b",10\n": "line 2: Student number is empty.",
            b"20230001,10,extra\n": "line 2: Expected 2 columns, found 3.",
            b"20230001,10\n20230001,20\n": "line 3: 20230001 appears again, first at grades.csv, line 2.",
        }
        for rows, message in cases.items():
            with self.subTest(rows=rows):
                self.assertContains(self.upload(csv_file(HEADER + rows)), message)
        self.assertFalse(Grade.objects.exists())

    def test_the_answer_comes_before_the_paste_grid(self):
        """A 70 row grid pushed the answer two screens down, so a click seemed to do nothing."""
        page = self.client.get(self.url).content.decode()
        self.assertLess(page.index('id="paste-grades-title"'), page.index('id="upload"'))
        answers = {
            "errors": (self.upload(csv_file(HEADER + b"20230001,500\n")), 'id="problems-title"'),
            "preview": (self.upload(csv_file(HEADER + b"20230001,40\n"), action="preview"), 'name="preview_token"'),
            "saved": (self.upload(csv_file(HEADER + b"20230001,40\n")), 'class="notice done"'),
        }
        for kind, (response, marker) in answers.items():
            with self.subTest(kind):
                page = response.content.decode()
                self.assertLess(page.index(marker), page.index('id="paste-grades-title"'))
                self.assertLess(page.index(marker), page.index('id="upload"'))

    def test_a_forged_preview_saves_nothing(self):
        """Only someone with SECRET_KEY can sign a preview; even then a score must pass the checks again."""
        from django.core import signing

        from .views import PREVIEW_SALT

        preview = signing.loads(self.preview(csv_file(HEADER + b"20230001,40\n")), salt=PREVIEW_SALT)
        for scores in ([[preview["scores"][0][0], "500"]], [[10**9, "40"]]):
            with self.subTest(scores=scores):
                forged = signing.dumps({**preview, "scores": scores}, salt=PREVIEW_SALT)
                self.assertContains(self.confirm(forged), "The preview is invalid")
        self.assertFalse(Grade.objects.exists())

    def test_file_errors(self):
        cases = [
            (b"", "empty.csv: File is empty."),
            (HEADER, "header-only.csv: File has no grade rows."),
            (b"number,score\n20230001,10\n", "wrong-header.csv: The first row must be student_number,score."),
            (b"student_number,score,name\n20230001,10,x\n", "extra.csv: The first row must be"),
            ("student_number,score\n20230001,10\nŞ,1\n".encode("cp1254"), "cp1254.csv: File is not UTF-8."),
            (HEADER + b'20230001,"10\n', "quote.csv: File could not be read"),
        ]
        for content, message in cases:
            name = message.split(":")[0]
            with self.subTest(name=name):
                self.assertContains(self.upload(csv_file(content, name)), message)
        self.assertContains(self.client.post(self.url, {"action": "import"}), "Choose at least one CSV file.")
        self.assertFalse(Grade.objects.exists())

    def test_large_file_is_rejected(self):
        with patch("grading.grade_import.MAX_FILE_SIZE", 10):
            response = self.upload(csv_file(HEADER + b"20230001,10\n", "big.csv"))
        self.assertContains(response, "big.csv: File is larger than 1 MB.")

    def test_student_in_two_files_is_an_error(self):
        response = self.upload(
            csv_file(HEADER + b"20230001,10\n", "a.csv"),
            csv_file(HEADER + b"20230002,20\n20230001,30\n", "b.csv"),
        )
        self.assertContains(response, "b.csv, line 3: 20230001 appears again, first at a.csv, line 2.")
        self.assertFalse(Grade.objects.exists())

    def test_preview_saves_nothing_and_confirm_marks_absent(self):
        Grade.objects.create(assessment=self.assessment, enrollment=self.enrollments[2], score=D(5))
        self.enrollments.append(
            Enrollment.objects.create(offering=self.offering, student=self.make_user("20230004", STUDENT))
        )
        response = self.upload(csv_file(HEADER + b"20230001,40\n20230003,45\n"), action="preview")

        self.assertContains(response, "2 grades will be saved, 1 of them replacing an existing grade.")
        self.assertContains(response, "20230003: 5.00 to 45.00")
        self.assertContains(response, 'value="20230002"')
        self.assertContains(response, 'value="20230004"')
        self.assertNotContains(response, 'value="20230003"')
        self.assertIsNone(self.grade(0))

        token = re.search(r'name="preview_token" value="([^"]+)"', response.content.decode()).group(1)
        response = self.confirm(token, absent=["20230002"])

        self.assertContains(response, "2 grades saved, 1 student marked absent.")
        self.assertEqual(self.grade(0).score, D(40))
        self.assertEqual((self.grade(1).status, self.grade(1).score), (Grade.Status.ABSENT, D(0)))
        self.assertEqual(self.grade(2).score, D(45))
        self.assertIsNone(self.grade(3))

    def test_preview_cannot_be_confirmed_twice(self):
        token = self.preview(csv_file(HEADER + b"20230001,40\n"))
        self.assertContains(self.confirm(token), "1 grade saved")
        Grade.objects.filter(pk=self.grade(0).pk).update(score=D(12))

        self.assertContains(self.confirm(token), "Grades for this assessment changed after the preview")
        self.assertEqual(self.grade(0).score, D(12))

    def test_confirm_rejects_tampered_or_foreign_token(self):
        token = self.preview(csv_file(HEADER + b"20230001,40\n"))
        self.assertContains(self.confirm(token[:-2] + "xx"), "The preview is invalid or has expired.")
        self.assertContains(self.confirm(token, absent=["20230001"]), "Only students suggested in the preview")

        other = self.make_user("co-teacher", INSTRUCTOR)
        self.offering.instructors.add(other)
        self.client.force_login(other)
        self.assertContains(self.confirm(token), "The preview is invalid or has expired.")
        self.assertFalse(Grade.objects.exists())

    def test_confirm_rejects_changed_enrollments_or_max_score(self):
        token = self.preview(csv_file(HEADER + b"20230001,40\n"))
        self.enrollments[2].delete()
        self.assertContains(self.confirm(token), "Enrollments in this course changed.")

        token = self.preview(csv_file(HEADER + b"20230001,40\n"))
        Assessment.objects.filter(pk=self.assessment.pk).update(max_score=D(45))
        self.assertContains(self.confirm(token), "The maximum score of this assessment changed.")
        self.assertFalse(Grade.objects.exists())

    def test_import_runs_at_serializable(self):
        seen = []

        def save_and_record(*args):
            with connection.cursor() as cursor:
                cursor.execute("SHOW transaction_isolation")
                seen.append(cursor.fetchone()[0])
            return save_scores(*args)

        save_scores = views._save_scores
        with patch("grading.views._save_scores", save_and_record):
            self.upload(csv_file(HEADER + b"20230001,40\n"))
        self.assertEqual(seen, ["serializable"])

    def conflict(self, times):
        """A second connection that clashes with the import the first `times` attempts.

        It reads grade 1 and adds an enrollment while the import has read the
        enrollments and is about to write grade 1. That is a read/write cycle,
        so PostgreSQL aborts the import.
        """
        settings = connection.settings_dict
        other = psycopg.connect(
            dbname=settings["NAME"], user=settings["USER"], password=settings["PASSWORD"],
            host=settings["HOST"], port=settings["PORT"],
        )
        self.addCleanup(other.close)
        late_students = [self.make_user(f"2023009{i}", STUDENT) for i in range(times)]
        save_scores = views._save_scores

        def commit_other_then_save(*args):
            if late_students:
                with other.cursor() as cursor:
                    cursor.execute("BEGIN ISOLATION LEVEL SERIALIZABLE")
                    cursor.execute(
                        "SELECT score FROM grading_grade WHERE assessment_id = %s", [self.assessment.pk]
                    )
                    cursor.execute(
                        "INSERT INTO grading_enrollment (offering_id, student_id) VALUES (%s, %s)",
                        [self.offering.pk, late_students.pop().pk],
                    )
                other.commit()
            return save_scores(*args)

        return patch("grading.views._save_scores", commit_other_then_save)

    def test_serialization_failure_saves_nothing_and_asks_to_retry(self):
        with self.conflict(views.IMPORT_ATTEMPTS):
            response = self.upload(csv_file(HEADER + b"20230001,40\n"))

        self.assertContains(response, "Choose the files again.", status_code=409)
        self.assertFalse(Grade.objects.exists())

    def test_one_serialization_failure_is_retried(self):
        """Two courses importing in the same term clash on shared index pages; the second try saves."""
        with self.conflict(1):
            response = self.upload(csv_file(HEADER + b"20230001,40\n"))

        self.assertContains(response, "1 grade saved")
        self.assertEqual(self.grade(0).score, D(40))

    def test_double_click_that_already_saved_says_so(self):
        # The first click saved these grades; the second fails to serialize (#103).
        Grade.objects.create(assessment=self.assessment, enrollment=self.enrollments[0], score=D(40))
        failure = OperationalError("could not serialize access")
        with patch("grading.views._save_scores", side_effect=failure), \
                patch("grading.views.is_serialization_failure", return_value=True):
            same = self.upload(csv_file(HEADER + b"20230001,40\n"))
            other = self.upload(csv_file(HEADER + b"20230001,41\n"))

        self.assertContains(same, "These grades were already saved")
        # Not a text search: the grid's own JS strings (#49) include this
        # phrase too, for an unrelated client-side message.
        self.assertNotContains(same, 'id="problems-title"')
        self.assertContains(other, "Choose the files again.", status_code=409)

    def test_failed_view_refresh_after_commit_still_reports_the_save(self):
        # The grades are committed before the refresh runs; a refresh error must
        # not turn that into a server error (#102).
        with patch("grading.signals.refresh_scores", side_effect=OperationalError("timeout")), \
                self.assertLogs("django.db.backends.base", level="ERROR"):
            response = self.upload(csv_file(HEADER + b"20230001,40\n"))

        self.assertContains(response, "1 grade saved")
        self.assertEqual(self.grade(0).score, D(40))

    def test_max_score_cannot_go_below_a_given_score(self):
        Grade.objects.create(assessment=self.assessment, enrollment=self.enrollments[0], score=D(45))
        self.assessment.max_score = D(40)
        with self.assertRaisesMessage(ValidationError, "A student already has 45"):
            self.assessment.full_clean()
        self.assessment.max_score = D(45)
        self.assessment.full_clean()

    def test_import_records_grade_change_history(self):
        self.assertContains(
            self.upload(csv_file(HEADER + b"20230001,10\n")),
            "1 grade saved",
        )
        grade = self.grade(0)

        self.assertContains(
            self.upload(csv_file(HEADER + b"20230001,15.50\n")),
            "1 grade saved",
        )

        history = GradeChange.objects.filter(grade_id=grade.pk)
        change = history.get(action=GradeChange.Action.UPDATED)
        self.assertEqual(change.changed_by, self.instructor.username)
        self.assertEqual(D(str(change.before["score"])), D("10.00"))
        self.assertEqual(D(str(change.after["score"])), D("15.50"))
        self.assertIsNotNone(change.changed_at)

        self.upload(csv_file(HEADER + b"20230001,15.50\n"))
        self.assertEqual(history.count(), 2)

    def test_admin_assessment_deletion_records_grade_history(self):
        grade = Grade.objects.create(
            assessment=self.assessment,
            enrollment=self.enrollments[0],
            score=D("10.00"),
        )
        admin_user = self.users.create_superuser(
            username="history-admin",
            password=None,
        )
        self.client.force_login(admin_user)

        response = self.client.post(
            reverse("admin:grading_assessment_delete", args=[self.assessment.pk]),
            {"post": "yes"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Grade.objects.filter(pk=grade.pk).exists())

        change = GradeChange.objects.get(
            grade_id=grade.pk,
            action=GradeChange.Action.DELETED,
        )
        self.assertEqual(change.changed_by, admin_user.username)
        self.assertEqual(D(str(change.before["score"])), D("10.00"))
        self.assertIsNone(change.after)


class TurkishImportMessageTests(TransactionTestCase):
    """The import's error messages follow the interface language (#49, #106)."""

    setUp = GradeImportTests.setUp
    make_user = GradeImportTests.make_user

    def post_tr(self, content, name="grades.csv"):
        self.client.force_login(self.instructor)
        return self.client.post(
            self.url, {"action": "preview", "csv_file": csv_file(content, name)}, HTTP_ACCEPT_LANGUAGE="tr",
        )

    def test_row_errors_are_in_turkish(self):
        response = self.post_tr(HEADER + b"20230001,60\n20239999,10\n")
        self.assertContains(response, "grades.csv, satır 2: Puan 0 ile 50,00 arasında olmalı.")
        self.assertContains(response, "grades.csv, satır 3: 20239999 bu derse kayıtlı değil.")

    def test_file_errors_are_in_turkish(self):
        response = self.post_tr(b"student_number;score;;\n20230001;40;;\n")
        self.assertContains(response, "Başlık satırının sonunda boş sütunlar var.")
        response = self.post_tr(b"student_number,score\n20230001,\"40,5\"\n")
        self.assertContains(response, "ondalık virgül kullanılmış")
