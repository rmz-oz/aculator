# Table sizes and index measurements

Measured 2026-12-29 on PostgreSQL 15.17, local machine, data from `python manage.py demo_data`. The CSE 321 report gives the sizes after `VACUUM FULL`, so they are smaller there. Rerun with `python manage.py measure_db --output docs/measurements.md`; absolute times depend on the machine, the ratios are what to compare.

## Tables and materialized views

Exact row counts (`count(*)`). Sizes from `pg_table_size`, `pg_indexes_size` and `pg_total_relation_size`; table size includes TOAST and the free space map.

| Name | Kind | Rows | Columns | Table | Indexes | Total |
|---|---|---:|---:|---:|---:|---:|
| `student_component_scores` | table | 10,631 | 5 | 3.4 MB | 1.5 MB | 5.0 MB |
| `grading_gradechange` | table | 0 | 7 | 3.8 MB | 1.2 MB | 4.9 MB |
| `grading_grade` | table, 11 partitions | 8,956 | 6 | 1.2 MB | 2.3 MB | 3.5 MB |
| `student_lo_scores` | table | 7,223 | 4 | 1.9 MB | 712.0 kB | 2.6 MB |
| `cross_course_po_scores` | table | 4,536 | 3 | 1.4 MB | 336.0 kB | 1.7 MB |
| `grading_enrollment` | table | 2,764 | 3 | 168.0 kB | 328.0 kB | 496.0 kB |
| `auth_user` | table | 589 | 11 | 200.0 kB | 112.0 kB | 312.0 kB |
| `grading_assessmentloweight` | table | 478 | 4 | 56.0 kB | 128.0 kB | 184.0 kB |
| `auth_user_groups` | table | 589 | 3 | 56.0 kB | 112.0 kB | 168.0 kB |
| `grading_lopoweight` | table | 406 | 4 | 56.0 kB | 96.0 kB | 152.0 kB |
| `grading_assessment` | table | 296 | 8 | 56.0 kB | 80.0 kB | 136.0 kB |
| `grading_coursesyllabus` | table | 10 | 4 | 80.0 kB | 32.0 kB | 112.0 kB |
| `grading_learningoutcome` | table | 219 | 4 | 56.0 kB | 48.0 kB | 104.0 kB |
| `auth_permission` | table | 116 | 4 | 40.0 kB | 48.0 kB | 88.0 kB |
| `grading_courseoffering` | table | 76 | 5 | 16.0 kB | 64.0 kB | 80.0 kB |
| `grading_courseoffering_instructors` | table | 99 | 3 | 8.0 kB | 64.0 kB | 72.0 kB |
| `grading_poaction` | table | 1 | 6 | 16.0 kB | 48.0 kB | 64.0 kB |
| `grading_pocomponent` | table | 11 | 4 | 16.0 kB | 48.0 kB | 64.0 kB |
| `grading_programoutcome` | table | 11 | 3 | 16.0 kB | 48.0 kB | 64.0 kB |
| `auth_group` | table | 3 | 2 | 8.0 kB | 48.0 kB | 56.0 kB |
| `grading_course` | table | 18 | 6 | 8.0 kB | 48.0 kB | 56.0 kB |
| `grading_planitem` | table | 60 | 9 | 8.0 kB | 48.0 kB | 56.0 kB |
| `grading_scansession` | table | 0 | 8 | 8.0 kB | 40.0 kB | 48.0 kB |
| `django_content_type` | table | 29 | 3 | 8.0 kB | 32.0 kB | 40.0 kB |
| `grading_questionscore` | table | 0 | 6 | 0 bytes | 40.0 kB | 40.0 kB |
| `grading_term` | table | 10 | 3 | 8.0 kB | 32.0 kB | 40.0 kB |
| `auth_group_permissions` | table | 0 | 3 | 0 bytes | 32.0 kB | 32.0 kB |
| `auth_user_user_permissions` | table | 0 | 3 | 0 bytes | 32.0 kB | 32.0 kB |
| `department_po_means` | materialized view | 10 | 3 | 16.0 kB | 16.0 kB | 32.0 kB |
| `django_admin_log` | table | 0 | 8 | 8.0 kB | 24.0 kB | 32.0 kB |
| `django_migrations` | table | 48 | 4 | 16.0 kB | 16.0 kB | 32.0 kB |
| `django_session` | table | 0 | 3 | 8.0 kB | 24.0 kB | 32.0 kB |
| `grading_coursefile` | table | 0 | 10 | 8.0 kB | 24.0 kB | 32.0 kB |
| `grading_scansheet` | table | 0 | 11 | 8.0 kB | 24.0 kB | 32.0 kB |
| `authtoken_token` | table | 0 | 3 | 0 bytes | 24.0 kB | 24.0 kB |
| `grading_markreminder` | table | 0 | 4 | 0 bytes | 24.0 kB | 24.0 kB |
| `grading_seenscores` | table | 0 | 4 | 8.0 kB | 16.0 kB | 24.0 kB |

## Indexes on the tables the queries read

| Table | Index | Size | Definition |
|---|---|---:|---|
| `cross_course_po_scores` | `cross_course_po_scores_pkey` | 336.0 kB | `USING btree (student_id, program_outcome_id)` |
| `grading_enrollment` | `grading_enrollment_offering_id_18fd2ea9` | 40.0 kB | `USING btree (offering_id)` |
| `grading_enrollment` | `grading_enrollment_pkey` | 80.0 kB | `USING btree (id)` |
| `grading_enrollment` | `grading_enrollment_student_id_8213fb46` | 48.0 kB | `USING btree (student_id)` |
| `grading_enrollment` | `uniq_enrollment` | 160.0 kB | `USING btree (offering_id, student_id)` |
| `grading_grade` | `grading_grade_assessment_id` | 288.0 kB | `USING btree (assessment_id)` |
| `grading_grade` | `grading_grade_enrollment_id` | 400.0 kB | `USING btree (enrollment_id)` |
| `grading_grade` | `grading_grade_pkey` | 744.0 kB | `USING btree (id, term_id)` |
| `grading_grade` | `uniq_grade` | 888.0 kB | `USING btree (enrollment_id, assessment_id, term_id)` |

## Query times

Each query ran 3 times to warm the cache, then 30 times with indexes allowed and 30 times with `enable_indexscan`, `enable_indexonlyscan` and `enable_bitmapscan` off for that transaction only. Times are the median of `Execution Time` from `EXPLAIN (ANALYZE, FORMAT JSON)`, planning not included.

| Query | Used by | With indexes (ms) | Plan | Without (ms) | Plan | Ratio |
|---|---|---:|---|---:|---|---:|
| Grades of one enrollment | scoring service, one student in one course | 0.055 | Index Scan, Seq Scan, Bitmap Heap Scan, Bitmap Index Scan | 0.661 | Seq Scan | 12.0x |
| Grades of one class | class report, every grade in one offering | 1.471 | Seq Scan, Bitmap Heap Scan, Bitmap Index Scan | 1.609 | Seq Scan | 1.1x |
| PO scores of one student | student profile, from cross_course_po_scores | 0.007 | Bitmap Heap Scan, Bitmap Index Scan | 0.285 | Seq Scan | 40.7x |
| Department mean per PO | department mean, what department_po_means stores | 1.024 | Seq Scan | 1.025 | Seq Scan | 1.0x |

The SQL, with the parameter the run used:

- Grades of one enrollment: `SELECT * FROM grading_grade WHERE enrollment_id = 1383`
- Grades of one class: `SELECT g.* FROM grading_grade g JOIN grading_enrollment e ON e.id = g.enrollment_id WHERE e.offering_id = 39`
- PO scores of one student: `SELECT * FROM cross_course_po_scores WHERE student_id = 291`
- Department mean per PO: `SELECT program_outcome_id, avg(score) FROM cross_course_po_scores GROUP BY program_outcome_id`

## Recomputing every score

`refresh_materialized_views()` recomputes every score table from scratch, as after fake_data or a restored backup. A grade change recomputes only its offering (`refresh_scores`, #79). Median of 10 runs: **547 ms** (min 529, max 569).

## Reading the numbers

- A lookup by one enrollment or one student is where the B-tree indexes pay off: without them PostgreSQL reads the whole table and filters.
- The class query filters by offering, but `grading_grade` is partitioned by term (#33) and the join reaches it through the enrollment, so PostgreSQL reads every partition and the index buys little. The class report reads its scores from the score tables and these grades only to count the evidence; at about 2 ms it is not worth a term filter yet.
- The department mean reads every row of the view either way, so the index cannot help and the two times match. It is the control row.
- Indexes cost space: on `grading_grade` they are larger than the table itself, and every grade insert updates them too.
- Planner statistics matter as much as the index: right after `fake_data`, before `ANALYZE`, PostgreSQL guesses row counts. The command runs `ANALYZE` first.
- A committed change to a score input recomputes only the offerings it touches, after the commit. The full rebuild above runs after fake_data, a restored backup, a moved term or a changed PO component, and every night in backup.yml to check that the kept tables match it.
- Times are medians on one machine with warm cache. They are not a benchmark of the server.
