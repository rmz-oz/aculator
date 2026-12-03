import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from .alms import ALMSError, load_gradebook


@override_settings(
    ALMS_BASE_URL="https://moodle.example.test",
    ALMS_TOKEN="test-token",
    ALMS_COURSE_MAP='{"12": 345}',
)
class ALMSLoaderTests(SimpleTestCase):
    @patch("grading.alms.HTTPSConnection")
    def test_loads_mapped_course_and_preserves_zero_and_missing_scores(self, connect):
        def report(user_id, number, score):
            return {
                "courseid": 345,
                "userid": user_id,
                "useridnumber": number,
                "gradeitems": [
                    {
                        "id": 410,
                        "itemname": "Final",
                        "itemtype": "mod",
                        "scaleid": 0,
                        "grademin": 0,
                        "grademax": 50,
                        "graderaw": score,
                    },
                    {"id": 500, "itemtype": "course"},
                ],
            }

        response = Mock(status=200)
        response.read.return_value = json.dumps({
            "usergrades": [
                report(1, "020230001", 0),
                report(2, "20230002", None),
            ],
            "warnings": [],
        }).encode()
        connect.return_value.getresponse.return_value = response

        result = load_gradebook(SimpleNamespace(pk=12))

        self.assertEqual(result, [{
            "id": "410",
            "name": "Final",
            "max_score": "50",
            "grades": [
                {"student_number": "020230001", "score": "0"},
                {"student_number": "20230002", "score": None},
            ],
        }])
        args, kwargs = connect.return_value.request.call_args
        self.assertEqual(args, ("POST", "/webservice/rest/server.php"))
        self.assertIn("courseid=345", kwargs["body"])
        self.assertIn("wsfunction=gradereport_user_get_grade_items", kwargs["body"])

    @patch("grading.alms.HTTPSConnection")
    def test_unmapped_offering_does_not_contact_moodle(self, connect):
        with self.assertRaises(ALMSError):
            load_gradebook(SimpleNamespace(pk=999))

        connect.assert_not_called()

    @patch("grading.alms.HTTPSConnection")
    def test_moodle_error_in_http_200_is_rejected(self, connect):
        response = Mock(status=200)
        response.read.return_value = b'{"exception":"moodle_exception","errorcode":"accessexception"}'
        connect.return_value.getresponse.return_value = response

        with self.assertRaises(ALMSError):
            load_gradebook(SimpleNamespace(pk=12))

    @patch("grading.alms.HTTPSConnection")
    def test_item_without_a_name_gets_its_id(self, connect):
        response = Mock(status=200)
        response.read.return_value = json.dumps({"usergrades": [{
            "courseid": 345, "userid": 1, "useridnumber": "20230001",
            "gradeitems": [{"id": 410, "itemname": None, "itemtype": "manual", "grademin": 0, "grademax": 10,
                            "graderaw": 5}],
        }], "warnings": []}).encode()
        connect.return_value.getresponse.return_value = response

        self.assertEqual(load_gradebook(SimpleNamespace(pk=12))[0]["name"], "#410")

    @override_settings(ALMS_BASE_URL="https://moodle.example.test:notaport")
    def test_bad_url_is_an_alms_error(self):
        with self.assertRaises(ALMSError):
            load_gradebook(SimpleNamespace(pk=12))
