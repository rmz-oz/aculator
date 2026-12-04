from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError, connection, transaction

from grading.grade_import import is_serialization_failure
from grading.materialized_views import SCORE_TABLES, refresh_materialized_views

ATTEMPTS = 3


class Command(BaseCommand):
    help = (
        "Recompute every score table and the department view from scratch. With --check, "
        "first say how many rows the kept tables had wrong, and fail if any."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--check",
            action="store_true",
            help="Compare the kept tables with a rebuild: a refresh that failed after a commit leaves them stale.",
        )

    def handle(self, *args, **options):
        if not options["check"]:
            refresh_materialized_views()
            self.stdout.write(self.style.SUCCESS(f"Recomputed {', '.join(SCORE_TABLES)}"))
            return
        for attempt in range(ATTEMPTS):
            try:
                wrong = self.compare()
                break
            except OperationalError as error:
                # A grade saved at the same moment wrote the same rows: try again.
                if not is_serialization_failure(error) or attempt == ATTEMPTS - 1:
                    raise
        if wrong:
            raise CommandError(
                "Score tables were stale, now recomputed: "
                + ", ".join(f"{table} {count} rows" for table, count in wrong.items())
            )
        self.stdout.write(self.style.SUCCESS(f"{', '.join(SCORE_TABLES)} matched a rebuild"))

    def compare(self):
        """Rows that differ between the kept tables and a rebuild, per table.

        One REPEATABLE READ snapshot for the copy and the rebuild: a grade
        committed in between would otherwise look like a stale table.
        """
        wrong = {}
        fresh = not connection.in_atomic_block  # inside a test the transaction has started already
        with transaction.atomic(), connection.cursor() as cursor:
            if fresh:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            for table in SCORE_TABLES:
                cursor.execute(f"CREATE TEMP TABLE kept_{table} ON COMMIT DROP AS SELECT * FROM {table}")
            refresh_materialized_views()
            for table in SCORE_TABLES:
                cursor.execute(
                    f"SELECT (SELECT count(*) FROM (TABLE {table} EXCEPT ALL TABLE kept_{table}) a)"
                    f" + (SELECT count(*) FROM (TABLE kept_{table} EXCEPT ALL TABLE {table}) b)"
                )
                count = cursor.fetchone()[0]
                if count:
                    wrong[table] = count
        return wrong
