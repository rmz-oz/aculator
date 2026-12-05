# Data design: normal form, schema shape, transactions

What the CSE 321 report asks about the data model, in one place. Table sizes are in
[measurements.md](measurements.md), the tables and keys in [er.png](er.png) (`manage.py er_diagram`), partitioning in
[partitioning.md](partitioning.md).

## Normal form

The tables the app writes are in third normal form. Every table has a surrogate `id` and a unique constraint on its
natural key, and every other column depends on that key alone:

| Table | Natural key (unique constraint) | Depends on it |
|---|---|---|
| `grading_term` | year, season | |
| `grading_programoutcome` | code | description |
| `grading_pocomponent` | program outcome, code | description |
| `grading_course` | code | name, catalogue ECTS |
| `grading_courseoffering` | course, term | ECTS of that term |
| `grading_learningoutcome` | offering, code | description |
| `grading_assessment` | offering, name | max score, the assessment it replaces |
| `grading_enrollment` | offering, student | |
| `grading_grade` | enrollment, assessment | status, score |
| `grading_assessmentloweight` | assessment, learning outcome | weight |
| `grading_lopoweight` | learning outcome, PO component | weight (1 to 5) |
| `grading_poaction` | program outcome | text, score then, who and when |

Many-to-many links (offering to instructors, user to groups) are their own tables. No column holds a list: weights,
outcomes and grades are rows, so a query can join and sum them.

### Where a column could be derived, and why it stays

| Column | Derivable from | Why it is stored |
|---|---|---|
| `grading_courseoffering.ects` | `grading_course.ects` | Not the same fact: the course's ECTS today against the ECTS it had that term. A catalogue edit must not move past PO scores (#80, decision 0004). |
| `grading_grade.term_id` | enrollment, offering, term | The partition key (#33). PostgreSQL wants it in the primary key, and only skips partitions when a query names it. A trigger refuses a term that is not the offering's, so the copy cannot disagree. |
| `student_lo_scores`, `student_component_scores`, `cross_course_po_scores` | grades and weights | Derived on purpose, recomputed per offering after each commit (decision 0010). Reading them costs a few milliseconds; computing from grades took seconds at 4,000 students. |
| `department_po_means` | the score tables | Materialized view, one row per PO, refreshed concurrently with the score tables. |
| `grading_gradechange.before`, `.after` | the grade row | History: a snapshot of what the row was. No foreign key, so a deleted grade keeps its history. |
| `grading_seenscores.scores` | the score tables | A snapshot of what the student saw last time, compared with today's scores (#52). |
| `grading_poaction.score_then` | the PO's mean | The mean when the action was written, so the head sees whether it moved since. |

The first two are guarded by the database; the rest are snapshots or caches whose source is never edited through them.

## Schema shape

The written side is a normalized OLTP schema: the app inserts and updates single grades, weights and enrollments,
and constraints in the database keep them valid.

The read side is shaped like a snowflake. The score tables are fact tables, one row per (offering, student, LO or
component) or (student, PO), with the score as the measure. The dimensions are themselves normalized: an offering
points to its course and term, a component to its PO. Reports join a fact table to one or two dimension tables
and group, which is what a star or snowflake is for. We did not flatten the dimensions into a star: they are small
(8 courses, 11 POs, a handful of terms) and the joins cost nothing measurable.

## Transactions and isolation

PostgreSQL's default is READ COMMITTED, and Django runs each statement in its own transaction unless a block says
otherwise. These places say otherwise:

| Where | Level | What it protects |
|---|---|---|
| Grade import, CSV and grid (`grade_import.py`, decision 0008) | SERIALIZABLE | Reads enrollments and grades, then writes grades. Two imports into the same course, or an enrollment change in between, would each succeed on data the other did not see. PostgreSQL aborts one with 40001; the page answers 409. All rows of all files are saved or none. |
| Grade import, preview to confirm | Two requests | The preview signs the scores with a hash of the current grades; confirm saves only if the hash still matches, so a preview cannot be confirmed over newer grades or twice. |
| Weights and syllabus save (`views.py`) | READ COMMITTED with `SELECT ... FOR UPDATE` on the offering | Two co-instructors saving at once: the second waits for the first, then finds the fingerprint changed and is told to reload. |
| Score refresh (`signals.py`, decision 0010) | After commit, own transaction, advisory lock | Runs once the change is committed, so it is not part of the SERIALIZABLE import and cannot make it fail. The lock makes two refreshes wait for each other instead of deleting and inserting the same student's rows at once. |
| Score change email (`signals.py`, #52) | Advisory lock around read, refresh, read | Two commits at once would both read the old scores and send the same email twice. The email itself goes after the response. |
| Grade history (`grade_history.py`) | `set_config(..., true)` inside the transaction | The trigger reads who changed the grade from a setting that ends with the transaction, so it cannot leak into the next request on the same connection. |
| Nightly score check (`refresh_materialized_views --check`) | REPEATABLE READ | Copies the score tables and rebuilds them on one snapshot, so a grade committed during the check does not show up as a difference. Retries on a serialization failure. |
| Partitioning migration 0012 | One transaction, all locks up front with a short timeout | Copies every grade and checks count and sums before switching; on a lock timeout it tries again instead of waiting behind a running import. |

`ATOMIC_REQUESTS` stays off: `SET TRANSACTION ISOLATION LEVEL` must be the first statement of a transaction, so the
import could not choose SERIALIZABLE inside a request-wide one.

Tests: `test_grade_import.py` checks the level inside the transaction and forces a real serialization failure from a
second connection; `test_score_tables.py` runs imports and refreshes from two threads at once; `test_closed_term.py`
and the import tests use `TransactionTestCase` because they need real transactions.
