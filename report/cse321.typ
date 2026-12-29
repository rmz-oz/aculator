#import "template.typ": *
#import "diagrams.typ": architecture, classes, er, er-rest, er-scores, gains
#import "sizes.typ": sizes

#show: report.with(
  course: "CSE 321 Data Systems",
  team: "Django Unchained",
  members: ("Ramiz Özdemir", "Esin Sarıaltın", "Yaren Sargın", "Rana İlgi Yılmaz"),
  repo: "github.com/rmz-oz/aculator",
)

= Introduction
aculator turns course grades into learning outcome (LO) and program outcome (PO) scores for every student of a department, and keeps the way from each score back to its grades.

- *Students* see one score per program outcome, its grades, and what a higher mark changes.
- *Instructors* set up a course from its syllabus and enter marks by typing, pasting, CSV, ALMS (our Moodle) or photos of graded papers, and say which question measures which outcome.
- *The head of department* sees every outcome by term, writes an action for a weak one, and downloads the accreditation file.
- *Everyone* has the calendar of the term and Ada, an assistant that answers from the person's own data. Ada proposes changes; only a click makes them.

= System design
#figure(architecture(), kind: image, caption: [What runs. The web app and the database are on Render in Frankfurt. Blue is the way of a grade. Dashed parts are built and tested, and are switched on with a key.])

*The way of a grade.* An import is checked and saved in one transaction, and a trigger writes every change to the history. After the commit, the function `refresh_scores` recomputes the scores of that course inside the database. Reports read these stored scores. Tests check that they equal a calculation from the grades.

== Other parts
#tbl(
  columns: (82pt, 1fr),
  header: ([Part], [In aculator]),
  [*Cache*], [No cache server. The score tables do that job in the database. Each process remembers the course list of the catalogue for a day.],
  [*Index*], [B-tree indexes in PostgreSQL (section 4). No separate search engine.],
  [*File system*], [No files need to be kept. Uploaded syllabuses and the small pictures of read marks are rows in the database, so one backup holds everything. Exam photos are not kept.],
  [*Notifications*], [E-mail when a student's outcome moves or an outcome falls below target, and for sign in links. No SMS.],
  [*Third parties*], [Bologna catalogue, a hosted large language model (LLM API), Brevo and ALMS. ALMS was tested against our own Moodle 4.5, not the university's. No AWS or S3: images are in the GitHub registry, backups are GitHub artifacts.],
)
// config/settings.py CACHES; bologna.py; mail.py; cover.py; decisions 0012 to 0016

== Classes
#figure(classes(), kind: image, caption: [The twelve core classes. #text(fill: blue)[\*] is many, #text(fill: blue)[1] is one. The dashed line is many to many: the instructors of an offering. A makeup exam is an assessment that replaces another one.])

#tbl(
  columns: (118pt, 142pt, 1fr),
  header: ([Class], [Belongs to], [Holds]),
  [*QuestionScore*], [Enrollment, Assessment, LearningOutcome], [score of an outcome in one exam],
  [*ScanSession*, *ScanSheet*], [Assessment; ScanSession], [one round of reading papers; one paper],
  [*PlanItem*, *CourseFile*], [CourseOffering], [days in the calendar; the uploaded file],
  [*CourseSyllabus*], [Course, one to one], [the syllabus of the catalogue],
  [*MarkReminder*], [Assessment, one to one], [the head asked for late marks],
  [*HeadRequest*], [User], [what the head asks an instructor for before a visit],
  [*GraduatingStudent*], [User, one to one], [the class about to graduate],
  [*DepartmentTarget*], [User], [each change of the target score, with its reason],
  [*POAction*], [ProgramOutcome, one to one], [the department's plan, the score that day],
  [*SeenScores*], [User, one to one], [scores at the last visit, to show what moved],
  [*GradeChange*], [no link, on purpose], [history outlives the grade],
)
// docs/classes.d2, generated from the models

= Data model
#figure(er(), kind: image, caption: [The core tables, without the `grading_` prefix. Bold is the primary key, an arrow marks a foreign key. The dashed line is `courseoffering_instructors`. `replaces_id` is the exam that a makeup replaces.])
#figure({ er-rest(); v(-2pt); er-scores() }, kind: image, caption: [The tables around the core; `source_id` is a `coursefile`; `student_id`, `to_id` and those ending in `by_id` are an `auth_user`. The blue frames are computed scores; `department_po_means` is a materialized view.])

== Tables and sizes
#sizes()
#text(size: 9pt, fill: grey)[Measured on 29 December 2026 on a laptop (PostgreSQL 15.17) with the data of the demo site: 589 accounts, 18 courses, 10 terms. Raw size is the table without its indexes. The whole database, indexes included, is 16 MB. `department_po_means` is the materialized view. Tables with 0 rows fill up in use.]
// fresh database: migrate, demo_data, VACUUM FULL; pg_database_size

== Schema
*The tables we write are normalized, in third normal form.* The core tables have a unique rule on their natural key, and the other columns depend on that key. Course weights, outcomes and grades are rows. The exceptions are JSON columns that are always read as a whole: the questions of an exam, the marks on a scanned paper, a syllabus, the grade history.

We keep a few copies on purpose. `courseoffering.ects` is the ECTS of that term, so a later catalogue change does not move old scores. `grade.term_id` is the partition key, and a trigger refuses a term that is not the offering's. `questionscore.grade_score` and `poaction.score_then` keep an old value.

*The side we read is a snowflake schema.* The score tables are the facts: one row per student and learning outcome, component or program outcome, the first two also per offering, with the score as the measure. The dimensions are normalized: an offering points to its course and term, a component to its program outcome. We did not flatten them into a star, because they are small.
// docs/data-design.md

= Scalability and fault tolerance
== Indexes
All 164 indexes, those of the partitions included, are B-trees, mostly on primary keys, unique rules and foreign keys. An index pays off when a query wants a few rows, and not when it reads most of the table.
// pg_indexes on the measured database, partitions included

#tbl(
  columns: (1fr, auto, auto, auto), align: (left, right, right, right),
  header: ([Query], [With index], [Without], [Gain]),
  [Outcome scores of one student, for the profile], [0.007 ms], [0.285 ms], [*41 times*],
  [Grades of one enrollment, for the calculation], [0.055 ms], [0.661 ms], [*12 times*],
  [Grades of one class], [1.471 ms], [1.609 ms], [1.1 times],
  [Department mean per outcome], [1.024 ms], [1.025 ms], [none],
)
// manage.py measure_db, 2026-12-29, demo data, medians of 30 runs
The third query gains little because it does not name the term, so it looks in every partition. Indexes also cost space: on `grade` they take 1.5 MB, the rows 0.7 MB.

== Precomputed results
`department_po_means` is a materialized view: the mean of every outcome over all students. It is refreshed with `CONCURRENTLY`, so readers do not wait. The scores per student began as materialized views too, but every refresh recomputed the whole database. They are now tables, and a change recomputes only its own course. We have no cubes.

#figure(
  gains((
    ("Import for a class of 72", "4,000 students, one import", 4.3, 0.24, "4.3 s, views refreshed in full", "0.24 s", "18 times"),
    ("Student profile", "50 users at once", 14870, 113, "14.87 s, mean computed on request", "0.113 s, mean stored", "132 times"),
    ("Grades of one class", "480,000 grades, 20 terms", 24.5, 7.6, "24.5 ms, one table", "7.6 ms, partitioned", "3 times"),
  )), kind: image,
  caption: [Before (grey) and after (blue), each pair on its own scale. Generated data on a laptop: decision note 10, load test of 4 December (6 times faster with one user), partition benchmark.],
)
// docs/decisions/0010; docs/locust_performance_report.md section 10; docs/partitioning.md

== Partitioning
Grades are the table that grows, and a report needs one term. So `grade` is partitioned by term, and a trigger creates the partition of a new term.

#code([From the migration `0012_partition_grades_by_term`])[```sql
CREATE TABLE grading_grade_new (...) PARTITION BY LIST (term_id);
-- in a trigger, for each new term
CREATE TABLE IF NOT EXISTS grading_grade_part_<id>
    PARTITION OF grading_grade FOR VALUES IN (<id>);
```]
The price: saving 1,551 generated grades of one term takes 2.8 s instead of 2.5 s, and a query that cannot name the term has to look in every partition. The app names the term wherever it can.

== Replication and failures
*One master and one slave,* with PostgreSQL streaming replication. The master writes every change to its log (WAL), and the slave receives and applies it. `scripts/replication_demo.sh` runs both on a laptop with our tables and 8,956 generated grades:

#tbl(
  columns: (118pt, 1fr),
  header: ([Step], [What we saw on 29 December]),
  [*Master gets a grade*], [The slave has it: 18.8 became 23.8 on both.],
  [*Slave gets a write*], [Refused: "cannot execute UPDATE in a read-only transaction".],
  [*Master crashes*], [The slave still answers with 23.8.],
  [*Slave is promoted*], [It takes writes, and aculator refreshes its scores there.],
)
The live site does not use it: the free plan has one database. Replication is asynchronous, so a crash can lose the last moments of writes, and a person starts the takeover.

#tbl(
  columns: (92pt, 1fr),
  header: ([What fails], [What happens]),
  [*App process*], [Render starts the container again.],
  [*New version*], [It must answer `/healthz/` first; until then the old one keeps running. Any older image can be deployed again.],
  [*Score refresh*], [The grades are already saved. The nightly check rebuilds the scores and compares.],
  [*Database*], [Restore last night's backup. It is encrypted, kept for 30 days, and restored into an empty database every night to prove that it works. Up to one day of grades can be lost.],
  [*A third party*], [The app works without it: marks can be typed, and the catalogue is only read when a course or its outcomes are set up.],
  [*Render*], [The same image and backup run on a laptop with Docker.],
)
We needed the backup once. The free database expired on 3 December, and we recreated it from the backup of 2 December.
// docs/failures.md, docs/sprints.md Sprint 5 and 6

= Consistency
PostgreSQL's default is READ COMMITTED, and Django commits each statement on its own. We ask for more in these places:

#tbl(
  columns: (112pt, 124pt, 1fr),
  header: ([Where], [Isolation level], [What it protects]),
  [*Grade import:* CSV, paste, ALMS], [SERIALIZABLE], [It reads enrollments and grades, then writes grades. Of two clashing imports PostgreSQL stops one with error 40001. All rows are saved, or none.],
  [*Mark sheet, weights, catalogue outcomes*], [READ COMMITTED with `SELECT ... FOR UPDATE`], [Two instructors of one course: the second save waits, and is refused if the questions, the weights, the outcomes or that student's marks changed meanwhile.],
  [*Score refresh*], [READ COMMITTED with an advisory lock], [Runs after the commit, so it cannot fail an import. Two refreshes wait for each other, so a score change is not e-mailed twice.],
  [*Nightly score check*], [REPEATABLE READ], [Compares the scores with a rebuild on one snapshot.],
)
// grade_import.py, marksheet.py, views.py, materialized_views.py, refresh_materialized_views.py

#code([From `grading/grade_import.py`])[```python
@contextmanager
def serializable_transaction():
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
        yield
```]
A CSV or pasted import that loses is tried up to three times, an ALMS import once; then the page says that nothing was saved. Preview and confirm are two requests, so the preview carries a hash of the current grades, and confirm saves only if it still matches. A test forces a real 40001.
// views.py IMPORT_ATTEMPTS = 3; test_grade_import.py

= Teamwork
We split the work by role in the first planning meeting. On the data side:

#tbl(
  columns: (96pt, 1fr), header: ([Member], [Carried out]),
  [*Ramiz Özdemir*], [Architecture and deployment, roles, partitioning migration, score tables, backups and restore test, course setup, reading papers, calendar, mark sheet and Ada],
  [*Yaren Sargın*], [ER diagram, generated data, first materialized views, index measurements, term on every grade, load tests, elective suggestions, weak outcome alerts],
  [*Esin Sarıaltın*], [Models and constraints, calculation of the scores, SERIALIZABLE grade import, grade history trigger, read only API, ALMS grades],
  [*Rana İlgi Yılmaz*], [Product owner and project board, course report, student profile, accessibility, Turkish and English interface, class threshold, department export],
)
