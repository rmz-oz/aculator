#import "template.typ": report, fig, asks
#import "po_overview.typ": po_overview

#show: report.with(
  course: "CSE 321 Data Systems, final report",
  title: "aculator",
  team: "Django Unchained",
  members: ("Yaren Sargın", "Esin Sarıaltın", "Rana İlgi Yılmaz", "Ramiz Özdemir"),
  repo: "https://github.com/rmz-oz/aculator",
)

= Main features
Aculator turns course grades into Learning Outcome (LO) and Program Outcome
(PO) scores for a department. A student signs in to see their own PO
profile: one number per outcome, next to the anonymous department mean, with
a breakdown of exactly which grades fed it. An instructor imports a class's
grades for one assessment, from a CSV file, pasted from Excel, a scanned
cover sheet read with a phone, or the university's ALMS gradebook, and reads
the class's LO and PO scores update as soon as the import is saved. The head
of department reads every course's report, the department's PO means by
term, and records the action taken for any PO below target; a weak PO also
emails the head and the course's instructors. The interface works in English
or Turkish, switched in the header.

= Architecture and classes
#fig("../docs/architecture.png", [What runs: one web app, PostgreSQL 16 on Render, backups and checks in GitHub Actions.], width: 62%)
#fig("../docs/classes.png", [Classes, generated from the models (`manage.py class_diagram`).])

- *Database:* PostgreSQL 16, one instance, on Render.
- *Web app:* Django 5.2 behind Gunicorn, one Render web service; static
  files are served from the same image by Whitenoise, no separate CDN.
- *Cache:* none. The score tables below already hold every PO and LO score
  precomputed, so there is no expensive query left for a cache to shortcut
  (decision 0010).
- *Index:* B-tree indexes on every foreign key a report or an import reads
  by, and on the grade table's partition key; measured ratios are in the
  next section.
- *File system:* none kept outside the container. The one place the app
  could store a file, a phone-scanned cover sheet, keeps its small crops as
  base64 PNG data URLs in a JSON column instead, so there is nothing to
  back up besides the database.
- *Notification:* email, through Django's SMTP backend, for a student whose
  scores moved since they last looked (#52) and for the head and
  instructors when a PO falls below target (#19); both are off by default
  and configured by environment variables.
- *Third parties:* Render (hosting), GitHub Actions and the GitHub
  Container Registry (CI, CD and nightly backups), the university's ALMS
  (read-only grade import) and Google Fonts (the interface's typeface).

= Data model and sizes
#fig("../docs/er.png", [Tables and keys.])
With the fake data used to measure it (400 students), the largest tables
are `student_component_scores` (12,038 rows, 21.6 MB with its indexes),
`student_lo_scores` (7,200 rows, 11.0 MB) and `cross_course_po_scores`
(4,282 rows, 6.2 MB); `grading_grade` itself is 9,600 rows across nine term
partitions. Full counts and sizes are in `docs/measurements.md`.

Every table the app writes is in third normal form: a surrogate `id`, a
unique constraint on its natural key (course code, offering's course and
term, enrollment's offering and student, and so on), and every other column
depending on that key alone. Two columns that could be derived are kept
instead: an offering's ECTS, copied from its course at creation so a later
catalogue edit does not move past PO scores (decision 0004), and a grade's
term, the partition key a trigger refuses to disagree with the enrollment
(#33).

The written side is this normalized OLTP schema. The read side is shaped
like a snowflake: the score tables are fact tables, one row per
(offering, student, LO or component) or (student, PO) with the score as the
measure, and the dimensions they join to (offering to course and term,
component to PO) are themselves normalized rather than flattened into a
star, since there are only 8 courses, 11 POs and a handful of terms and the
extra joins cost nothing measurable (`docs/data-design.md`).

= Indexes, materialized views, partitioning, replication
All indexes are PostgreSQL's default B-tree. Measured on the fake data,
looking up one student's or one enrollment's grades by its indexed foreign
key is 22 to 67 times faster than the sequential scan it replaces; a query
that has to read every row regardless, the department mean per PO, measures
the same with or without the index, the control case.

#table(
  columns: 3,
  [*Query*], [*Used by*], [*Indexed vs. sequential scan*],
  [Grades of one enrollment], [Scoring service], [22.3x],
  [PO scores of one student], [Student profile], [67.5x],
  [Department mean per PO], [Department overview, no index helps], [1.0x],
)

Only one of the three outcome views is still a PostgreSQL materialized
view: `department_po_means`, one row per PO, refreshed concurrently in a
few milliseconds after every change. The other two, `student_lo_scores` and
`cross_course_po_scores`, and a third, `student_component_scores`, were
promoted from materialized views to plain tables in decision 0010, because
refreshing a view in full after every grade cost seconds once the
department reached a few thousand students. They are now recomputed only
for the offerings and students a change actually touches, a SQL function
called once after the transaction commits; the same SQL as before, so the
numbers match to the last digit. A plain view over the table,
`course_po_scores`, keeps the class report's own query unchanged.

The grade table, the largest and the one every import writes, is
partitioned by term (`LIST (term_id)`, #33): one partition per term,
created with the term and dropped with it. A class report or an import
never needs a second term, and naming it lets PostgreSQL plan and lock only
that partition instead of all of them; measured on 480,000 grades across 20
terms, the class report's grade query ran three times faster partitioned,
at the cost of saving a class's grades about 13% slower
(`docs/partitioning.md`).

The free Render plan has one database and no standby, so fault tolerance
here is backups, not replication. Every night, `scripts/backup.sh` dumps
the database, encrypts it, and a second job restores that dump into an
empty PostgreSQL and compares a row-count-and-checksum fingerprint of every
table before declaring it good; a backup that cannot be restored shows up
as a red run the next morning instead of on the day it is needed
(`docs/failures.md`). Real PostgreSQL streaming replication is described
rather than run: a standby applies the primary's write-ahead log a few
seconds behind (or not behind at all, synchronously, at the cost of every
write waiting), can be promoted on failover, can serve the class reports
and student profiles as read-only queries so imports do not compete with
them, and keeping its WAL alongside the nightly dump would allow restoring
to any moment rather than only to last night.

= Transactions
PostgreSQL's default is READ COMMITTED, and Django opens one transaction
per statement unless told otherwise. The places that say otherwise:

#table(
  columns: 3,
  [*Where*], [*Level*], [*What it protects*],
  [Grade import, CSV and grid], [SERIALIZABLE], [Reads enrollments and grades, then writes grades; two imports of the same course, or an enrollment change in between, would each act on data the other did not see. PostgreSQL aborts one with 40001 and the page answers 409. All rows of every file are saved, or none.],
  [Grade import, preview to confirm], [Two requests], [The preview signs the parsed scores with a hash of the current grades; confirm saves only if the hash still matches, so a stale or already-confirmed preview cannot be saved again.],
  [Weights and syllabus save], [READ COMMITTED, `SELECT ... FOR UPDATE`], [Two co-instructors saving at once: the second waits, then finds the fingerprint changed and is asked to reload.],
  [Score refresh (signals.py)], [After commit, own transaction, advisory lock], [Runs once the change is committed, so it cannot make the SERIALIZABLE import fail; the lock stops two refreshes from writing the same student's rows at once.],
  [Score-change email], [Advisory lock around read, refresh, read], [Two commits at once would otherwise both read the old score and send the same notice twice. The email itself is sent after the response.],
  [Grade history trigger], [`set_config(...)` inside the transaction], [The trigger reads who changed the grade from a setting that ends with the transaction, so it cannot leak into the next request on the same connection.],
  [Nightly score check], [REPEATABLE READ], [Copies and rebuilds the score tables on one snapshot, so a grade saved during the check is not reported as a difference; retries on a serialization failure.],
  [Partitioning migration 0012], [One transaction, every lock up front, short timeout], [Copies every grade and checks its count and sums before switching; on a lock timeout it tries again rather than waiting behind a running import.],
)

`ATOMIC_REQUESTS` stays off: `SET TRANSACTION ISOLATION LEVEL` has to be the
first statement of a transaction, which a request-wide one would not allow
the import to choose. `test_grade_import.py` checks the isolation level
from inside the view and forces a real serialization failure from a second
connection; `test_score_tables.py` runs imports and refreshes from two
threads at once.

= Who did what
- *Yaren Sargın:* Database design, ER diagram,
  fake data generation, materialized views,
  database partitioning, performance measurements,
  load testing, elective suggestions and weak PO alerts.

- *Esin Sarıaltın:* Core models, LO and PO calculation,
  grade import, grade history, API development,
  Moodle integration and calculation engine.

- *Rana İlgi Yılmaz:* Product ownership, backlog
  management, frontend development, student profile,
  course reports, accessibility and bilingual interface.

- *Ramiz Özdemir:* Team leadership, software architecture,
  CI/CD, deployment, permissions, database backups
  and report templates.

#pagebreak()
#heading(numbering: none)[Appendix: program outcomes and actions]
#po_overview("data/po_overview.json")
