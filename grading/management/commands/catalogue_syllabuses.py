import json

from django.core.management.base import BaseCommand

from grading.bologna import CatalogueError, fetch_details
from grading.course_syllabus import SAVED
from grading.models import Course


class Command(BaseCommand):
    help = "Read the syllabus of every course from the university's catalogue again and keep the texts in syllabuses.json."

    def handle(self, *args, **options):
        found = {}
        for code in Course.objects.values_list("code", flat=True):
            try:
                found[code], _page = fetch_details(code)
            except CatalogueError as error:
                self.stdout.write(f"{code}: {error}")
        if found:
            SAVED.write_text(json.dumps(found, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        self.stdout.write(f"{len(found)} courses kept: {', '.join(sorted(found))}")
