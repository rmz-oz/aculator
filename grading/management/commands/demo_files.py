from django.core.management.base import BaseCommand, CommandError

from grading import demo_files


class Command(BaseCommand):
    help = (
        "Write docs/demo_files again from the demo data (#107). With --check, change nothing and fail "
        "if a file is out of date or does not do what docs/demo_scenarios.md says."
    )

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=42, help="The seed demo_data used.")
        parser.add_argument("--check", action="store_true", help="Change nothing; fail on any problem.")

    def handle(self, *args, **options):
        if options["check"]:
            found = demo_files.problems(options["seed"])
            if found:
                raise CommandError("\n".join(found))
            self.stdout.write("The demo files match the demo data and do what the docs say.")
            return
        files = demo_files.build(options["seed"])
        written = 0
        for name, data in files.items():
            path = demo_files.FOLDER / name
            if not path.is_file() or path.read_bytes() != data:
                path.write_bytes(data)
                written += 1
        self.stdout.write(f"{written} of {len(files)} demo files written.")
