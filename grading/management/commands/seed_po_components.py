from django.core.management.base import BaseCommand

from grading.models import POComponent, ProgramOutcome
from grading.parts import PARTS, save


class Command(BaseCommand):
    help = "Split every program outcome into MÜDEK's parts. An outcome that is split already stays as it is."

    def handle(self, *args, **options):
        before = POComponent.objects.count()
        for code in PARTS:
            po = ProgramOutcome.objects.filter(code=code).first()
            if po is None:
                self.stdout.write(self.style.WARNING(f"Skipped missing {code}."))
            else:
                save(po, {})
        self.stdout.write(self.style.SUCCESS(f"Created {POComponent.objects.count() - before} components."))
