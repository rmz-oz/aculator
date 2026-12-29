import json
from pathlib import Path

from django.test import SimpleTestCase, TestCase
from django.urls import reverse


class SignInPageTests(TestCase):
    def test_the_page_asks_in_the_readers_language(self):
        response = self.client.get(reverse("login"), HTTP_ACCEPT_LANGUAGE="tr")
        self.assertContains(response, 'placeholder="Program outcome (PO) nedir?"')
        self.assertContains(response, 'class="campus"')


class AnswerBankTests(SimpleTestCase):
    """answers.json, looked up in the browser when somebody types a question."""

    bank = json.loads((Path(__file__).parent / "static/grading/answers.json").read_text())

    def lines(self):
        for entry in self.bank["answers"]:
            for language in ("tr", "en"):
                answer = entry[language]["answer"]
                for line in answer if isinstance(answer, list) else [answer]:
                    yield entry["id"], line
        for shape, lines in self.bank["unknown"].items():
            for line in lines:
                yield from ((shape, line["tr"]), (shape, line["en"]))

    def test_every_answer_is_short_and_in_both_languages(self):
        for name, line in self.lines():
            with self.subTest(name):
                self.assertTrue(line.strip())
                self.assertLessEqual(len(line.split()), 40)

    def test_names_are_unique_and_links_are_official(self):
        names = [entry["id"] for entry in self.bank["answers"]]
        self.assertEqual(len(names), len(set(names)))
        for entry in self.bank["answers"]:
            if "link" in entry:
                self.assertRegex(entry["link"], r"^https://([a-z]+\.)?acibadem\.edu\.tr/")
