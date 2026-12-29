# Sprints

Velocity and short meeting notes, one section per sprint. Points come from the `points:` labels on issues
(planning poker). `main` is tagged `sprint-N` when the sprint closes.

Board: [GitHub Projects](https://github.com/users/rmz-oz/projects/1), set up by Ramiz, run by Rana as product owner.

## Sprint 1 (2026-10-29 to 2026-11-05): Skeleton, models, diagrams

| | points |
|---|---|
| Planned | 22 |
| Done | 20 |

| # | Issue | Assignee | Points | Status |
|---|---|---|---|---|
| [#1](https://github.com/rmz-oz/aculator/issues/1) | Django project skeleton on PostgreSQL | rmz-oz | none | done before points were set, PR [#23](https://github.com/rmz-oz/aculator/pull/23) |
| [#2](https://github.com/rmz-oz/aculator/issues/2) | Core models | esinsarialtin | 5 | done, PR [#26](https://github.com/rmz-oz/aculator/pull/26) |
| [#3](https://github.com/rmz-oz/aculator/issues/3) | ER diagram | sarginyaren | 2 | done, PR [#64](https://github.com/rmz-oz/aculator/pull/64) |
| [#4](https://github.com/rmz-oz/aculator/issues/4) | Architecture diagram | rmz-oz | 2 | done, PR [#24](https://github.com/rmz-oz/aculator/pull/24) |
| [#5](https://github.com/rmz-oz/aculator/issues/5) | Fake data command | sarginyaren | 5 | done, PR [#66](https://github.com/rmz-oz/aculator/pull/66) |
| [#6](https://github.com/rmz-oz/aculator/issues/6) | Project board and sprint routine | ranayilmazz | 2 | moved to Sprint 2 |
| [#7](https://github.com/rmz-oz/aculator/issues/7) | Screen sketches | ranayilmazz | 2 | done, PR [#63](https://github.com/rmz-oz/aculator/pull/63) |
| [#27](https://github.com/rmz-oz/aculator/issues/27) | CI passes with zero tests | rmz-oz | 1 | done, PR [#28](https://github.com/rmz-oz/aculator/pull/28) |
| [#29](https://github.com/rmz-oz/aculator/issues/29) | Deploy main to Render | rmz-oz | 3 | done, PR [#30](https://github.com/rmz-oz/aculator/pull/30) |

Extra work, no points: decision notes on outcome weights ([#62](https://github.com/rmz-oz/aculator/pull/62)) and visual language ([#58](https://github.com/rmz-oz/aculator/pull/58)), deploy waits for the new commit to be live ([#61](https://github.com/rmz-oz/aculator/pull/61)).

`main` tagged `sprint-1` at 3464d73.

### Planning (2026-10-29)

- One week sprints, Thursday to Thursday. Milestones Sprint 1 to Sprint 3 opened first, later extended to Sprint 8 (Dec 24).
- Roles: Ramiz architecture and team lead, Yaren data (ER diagram, fake data), Esin backend and calculation, Rana product owner and UI.
- Sprint 1 goal: Django on PostgreSQL, core models, ER and architecture diagrams, fake data, screen sketches, board.
- Weight between courses is ECTS, editable per course. LO to PO weights are integers 1 to 5.

### Review (2026-11-05)

- 20 of 22 points done. Only #6 left, moved to Sprint 2.
- Every PR needs one approval. The first week showed that a comment saying "looks good" is not an approval, so reviews took longer than the code. From now on use the Approve button.
- App runs on Render from `main`. Deploy now waits until the new commit is live.
- Fake data is reproducible with `--seed`, covers 11 POs and is tested (18 tests).
- Carry over to Sprint 2: #6, class diagram PR #65, Getting Real notes PR #59.

## Sprint 2 (2026-11-05 to 2026-11-12): Calculation, views, mid semester presentation

| | points |
|---|---|
| Planned | 34 |
| Done | 34 |

| # | Issue | Assignee | Points | Status |
|---|---|---|---|---|
| [#6](https://github.com/rmz-oz/aculator/issues/6) | Project board and sprint routine | ranayilmazz | 2 | done, PR [#76](https://github.com/rmz-oz/aculator/pull/76) |
| [#8](https://github.com/rmz-oz/aculator/issues/8) | LO and PO calculation | esinsarialtin | 5 | done, PR [#71](https://github.com/rmz-oz/aculator/pull/71) |
| [#9](https://github.com/rmz-oz/aculator/issues/9) | Materialized views for student profiles | sarginyaren | 8 | done, PR [#74](https://github.com/rmz-oz/aculator/pull/74) |
| [#10](https://github.com/rmz-oz/aculator/issues/10) | Roles and permissions | rmz-oz | 5 | done, PR [#68](https://github.com/rmz-oz/aculator/pull/68) |
| [#11](https://github.com/rmz-oz/aculator/issues/11) | Course report page | ranayilmazz | 5 | done, PR [#75](https://github.com/rmz-oz/aculator/pull/75) |
| [#12](https://github.com/rmz-oz/aculator/issues/12) | CSE 321 checkpoint presentation and report | rmz-oz | 3 | done, PR [#73](https://github.com/rmz-oz/aculator/pull/73) |
| [#25](https://github.com/rmz-oz/aculator/issues/25) | PO components | esinsarialtin | 3 | done, PR [#78](https://github.com/rmz-oz/aculator/pull/78) |
| [#31](https://github.com/rmz-oz/aculator/issues/31) | Class diagram | rmz-oz | 1 | done, PR [#65](https://github.com/rmz-oz/aculator/pull/65) |
| [#34](https://github.com/rmz-oz/aculator/issues/34) | Getting Real notes | rmz-oz | 1 | done, PR [#59](https://github.com/rmz-oz/aculator/pull/59) |
| [#60](https://github.com/rmz-oz/aculator/issues/60) | Deploy check can pass on the old version | rmz-oz | 1 | done in Sprint 1, PR [#61](https://github.com/rmz-oz/aculator/pull/61) |

### Planning (2026-11-05)

- Sprint 2 goal: get the LO/PO calculation running end-to-end, ship the first real views (course report, student profile), add roles and permissions, and reach the CSE 321 checkpoint on Nov 12.
- Carried over from Sprint 1: #6 (this board). Landed during the sprint: class diagram PR #65, Getting Real notes PR #59.

### Review (2026-11-12)

- 34 of 34 points done. #60 (1 point) was finished in Sprint 1 but only labelled for Sprint 2, so real Sprint 2 work is 33. Velocity so far: 20, 34. Average 27.
- Calculation, materialized views, roles, PO components and the course report run on Render from `main`.
- Mid semester slides and report presented in CSE 321 on Nov 12. The same slides cover CSE 311, which has no presentation date yet (#16).
- Found while preparing the slides, opened for Sprint 4: the course report does not read the materialized views (#79), changing a course's ECTS changes old reports (#80), `docker compose` starts only the database (#81). The free Render database expires on Dec 3 (#82).
- Student profile (#14) was in the Sprint 2 goal but not in the sprint, it is in Sprint 3.
- Nothing carries over.

`main` tagged `sprint-2` when this lands.

## Sprint 3 (2026-11-12 to 2026-11-19): Grade entry, student profile, login

| | points |
|---|---|
| Planned | 29 |
| Done | 29 |

| # | Issue | Assignee | Points |
|---|---|---|---|
| [#13](https://github.com/rmz-oz/aculator/issues/13) | Bulk grade import from CSV | esinsarialtin | 5 |
| [#14](https://github.com/rmz-oz/aculator/issues/14) | Student PO profile page | ranayilmazz | 5 |
| [#15](https://github.com/rmz-oz/aculator/issues/15) | Index and table size measurements | sarginyaren | 3 |
| [#41](https://github.com/rmz-oz/aculator/issues/41) | How a score was computed | rmz-oz | 5 |
| [#42](https://github.com/rmz-oz/aculator/issues/42) | Not enough evidence state | esinsarialtin | 2 |
| [#43](https://github.com/rmz-oz/aculator/issues/43) | Property tests for the calculation | esinsarialtin | 2 |
| [#44](https://github.com/rmz-oz/aculator/issues/44) | Playwright tests and screenshots in CI | rmz-oz | 3 |
| [#72](https://github.com/rmz-oz/aculator/issues/72) | Missing grade vs absent | rmz-oz | 2 |
| [#77](https://github.com/rmz-oz/aculator/issues/77) | Login page for instructors and students | ranayilmazz | 2 |

### Planning (2026-11-12)

- Goal: an instructor logs in and enters grades (CSV, optical reader lists), a student sees their own PO profile, absent and not yet entered grades are told apart.
- 29 points, close to the average of 27.
- #16 (CSE 311 presentation) left the sprint: no presentation on Nov 17, it comes back when there is a new date.
- #17 and #18 were 8 points each and are split into sub-issues (#83, #84 and #85 to #87).

### Review (2026-11-19)

- 29 of 29 points done. Velocity so far: 20, 34, 29. Average 28.
- An instructor signs in, sees the courses they teach and imports an assessment's grades from CSV (#92): one SERIALIZABLE transaction, preview first, students in no file can be marked absent. Only the offering's own instructors may enter grades; the head reads every report but enters none (decision 0007).
- A student signs in to their PO profile (#93): one number per PO, the department mean once at least 5 students have a score, and for each PO the grades it came from (#41, a ring on the profile and a slopegraph on the detail page). The contributions add up to the score exactly and are tested against the calculation for every fake student.
- A PO target of 70 colours the profile: red below target, black below the department mean, blue otherwise (decision 0006). A score that rests on one assessment shows as "1 grade" and stays out of class averages (#42, #95).
- Absent and not entered grades are told apart (#89). Hypothesis tests cover the calculation (#91). Playwright runs the main flows in CI with screenshots (#90). `measure_db` reproduces the table sizes and index timings for the CSE 321 report (#94).
- Found during review and fixed before merging: a PR that put back an old `models.py` and dropped the absent grade rules; instructors could see a student's other courses on the profile; the department mean gave away a classmate's score with two students; the score views did not refresh after weight or ECTS changes; the class query skipped its index until `ANALYZE`; CI failed when the Ubuntu mirror timed out.
- The optical reader layout from #13 needs a real export; it is #96 in Sprint 4.

`main` tagged `sprint-3` when this lands.

## Sprint 4 (2026-11-19 to 2026-11-26): Reliability and data

| # | Issue | Assignee | Points |
|---|---|---|---|
| [#32](https://github.com/rmz-oz/aculator/issues/32) | Backups and failure plan | rmz-oz | 3 |
| [#33](https://github.com/rmz-oz/aculator/issues/33) | Partition grades by term | sarginyaren | 5 |
| [#35](https://github.com/rmz-oz/aculator/issues/35) | Grade change history | esinsarialtin | 3 |
| [#45](https://github.com/rmz-oz/aculator/issues/45) | Accessibility checks | ranayilmazz | 3 |
| [#46](https://github.com/rmz-oz/aculator/issues/46) | Demo role switcher | rmz-oz | 1 |
| [#47](https://github.com/rmz-oz/aculator/issues/47) | Paste grades from Excel | esinsarialtin | 3 |
| [#79](https://github.com/rmz-oz/aculator/issues/79) | Course report reads the materialized views | sarginyaren | 3 |
| [#80](https://github.com/rmz-oz/aculator/issues/80) | Keep the ECTS of a course with its offering | esinsarialtin | 2 |
| [#81](https://github.com/rmz-oz/aculator/issues/81) | docker compose runs the whole app | rmz-oz | 1 |
| [#82](https://github.com/rmz-oz/aculator/issues/82) | Render database is deleted on Dec 3 | rmz-oz | 2 |
| [#96](https://github.com/rmz-oz/aculator/issues/96) | Optical reader export through the CSV import | esinsarialtin | 2 |

### Planning (2026-11-19)

- Goal: nothing is lost when the free database expires on Dec 3, grades keep a history, and the report reads the precomputed views.
- 28 points, at the average of 28. #79 goes to Yaren, who built the materialized views; #80 to Esin with the calculation; #81 to Ramiz with deploy.

### Review (2026-11-26)

- 24 of 28 planned points done, plus 6 points that came up during the sprint (#100 to #103). Velocity so far: 20, 34, 29, 30. Average 28.
- Backups run every night as an encrypted artifact and each one is restored into an empty database to check it (#32). What to do when something breaks is in `docs/failures.md`.
- Grades are partitioned by term in two steps, first the term column and then the partitions (#33). The course report went from 26 to 9 ms, saving a grade is 13% slower (`docs/partitioning.md`).
- Every grade change is kept with who made it and when (#35). Grades can be pasted from Excel into the grid (#47). An offering keeps the ECTS it was taught with, so editing a course does not change old reports (#80).
- The course report reads score tables that are recomputed per offering after a change, not every view at once (#79, decision 0010).
- axe runs in CI, every page is checked at 320 px, wide tables scroll on their own (#45).
- `docker compose up` starts the whole app and `DEMO=1` adds a role switcher (#81, #46). Demo data now includes realistic mistakes: a wrong max score, a duplicate column, a course with no LOs and more (#100). Three bugs found this way were fixed: scores above 100 after lowering a max score (#101), a 500 when the view refresh failed after saving (#102), a double click on Import that said nothing was saved (#103).
- Not done: #82, the new Render database can only be created between Dec 1 and 3 (decision 0009). #96 still needs a real export from the optical reader. Both move to Sprint 5.
- Found and left open: two imports into the same term at the same time sometimes get a 409 because of SERIALIZABLE; the second one can retry.

`main` tagged `sprint-4` when this lands.

## Sprint 5 (2026-11-26 to 2026-12-03): Real course cases and setup from the syllabus

| # | Issue | Assignee | Points |
|---|---|---|---|
| [#48](https://github.com/rmz-oz/aculator/issues/48) | Open API with OpenAPI docs | esinsarialtin | 5 |
| [#49](https://github.com/rmz-oz/aculator/issues/49) | Turkish and English interface | ranayilmazz | 5 |
| [#50](https://github.com/rmz-oz/aculator/issues/50) | Load test | sarginyaren | 3 |
| [#82](https://github.com/rmz-oz/aculator/issues/82) | Render database is deleted on Dec 3 | rmz-oz | 2 |
| [#85](https://github.com/rmz-oz/aculator/issues/85) | Read LOs from a syllabus PDF | rmz-oz | 3 |
| [#86](https://github.com/rmz-oz/aculator/issues/86) | Read the LO-PO matrix from a syllabus PDF | rmz-oz | 3 |
| [#87](https://github.com/rmz-oz/aculator/issues/87) | Instructor checks and saves the parsed syllabus | rmz-oz | 2 |
| [#96](https://github.com/rmz-oz/aculator/issues/96) | Optical reader export through the CSV import | esinsarialtin | 2 |
| [#104](https://github.com/rmz-oz/aculator/issues/104) | Course retake: only the attempt that counts goes into PO scores | rmz-oz | 3 |
| [#105](https://github.com/rmz-oz/aculator/issues/105) | Makeup exam (bütünleme) replaces the final | rmz-oz | 3 |
| [#106](https://github.com/rmz-oz/aculator/issues/106) | Grade import errors that say what to fix | esinsarialtin | 2 |

### Planning (2026-11-26)

- Goal: retakes and makeup exams count the way the university counts them, a course can be set up from its syllabus PDF, and the database moves before Dec 3.
- 33 points, above the average of 28. #82 and #96 carried over from Sprint 4.

### Review (2026-12-03)

- 26 of 33 planned points done. Velocity so far: 20, 34, 29, 30, 26. Average 28.
- Retakes count once and a makeup exam replaces the final, even when it is lower (#104, #105, decision 0011, regulation of 20 Sep 2026 art. 29/2, 32/9, 37).
- LOs and LO-PO levels come from the university's Bologna catalogue instead of the syllabus PDF: no Fall 2026 CSE syllabus has an LO-PO table, the catalogue has one for every course in the same layout (#85, #86, #87, decision 0012). The instructor checks the preview and saves; nothing is written before.
- A course can be set up without the admin: assessment weights per LO, a makeup for the final, and the PO page names the final a makeup replaced (#122, unplanned).
- Turkish and English interface with a switch in the header (#49). Read-only API with OpenAPI docs (#48). Grade CSV errors say how to fix the file (#106).
- Not done: #82, the Render database is recreated on Dec 4, one day after the old one is deleted; the site is down in between. #96 still has no optical reader export. #50 was not started. All three move to Sprint 6.

`main` tagged `sprint-5` when this lands.

## Sprint 6 (2026-12-03 to 2026-12-10): Grades from ALMS, alerts and a user test

| # | Issue | Assignee | Points |
|---|---|---|---|
| [#84](https://github.com/rmz-oz/aculator/issues/84) | Match ALMS grade items to assessments with a preview | esinsarialtin | 5 |
| [#83](https://github.com/rmz-oz/aculator/issues/83) | Read the gradebook from a local Moodle | esinsarialtin | 3 |
| [#54](https://github.com/rmz-oz/aculator/issues/54) | Calculation engine as a package | esinsarialtin | 3 |
| [#96](https://github.com/rmz-oz/aculator/issues/96) | Optical reader export through the CSV import | esinsarialtin | 2 |
| [#55](https://github.com/rmz-oz/aculator/issues/55) | User test with five people | ranayilmazz | 3 |
| [#51](https://github.com/rmz-oz/aculator/issues/51) | Elective suggestions | sarginyaren | 5 |
| [#19](https://github.com/rmz-oz/aculator/issues/19) | Weak PO alerts and improvement log | sarginyaren | 5 |
| [#50](https://github.com/rmz-oz/aculator/issues/50) | Load test | sarginyaren | 3 |
| [#52](https://github.com/rmz-oz/aculator/issues/52) | Score change notice | rmz-oz | 3 |
| [#53](https://github.com/rmz-oz/aculator/issues/53) | Command palette | rmz-oz | 2 |
| [#82](https://github.com/rmz-oz/aculator/issues/82) | Render database is deleted on Dec 3 | rmz-oz | 2 |

### Planning (2026-12-03)

- Goal: an instructor takes grades from ALMS with a preview; the head sees POs under target and records what is done about them, with an email (MÜDEK closing the loop, #19); a student sees which PO moved after new grades (#52) and which electives feed a weak PO (#51); five people try the app and what they hit becomes issues (#55).
- 36 points, above the average of 28: 29 new and 7 carried over (#82, #96, #50). #83, #84 and #54 were opened as pull requests on the first day.
- Report section 2 numbers come from the milestones: `python scripts/sprint_stats.py --check` writes `docs/report-data/` and fails if the velocity here differs from GitHub.

### Review (2026-12-10)

- 21 of 36 planned points done. Velocity so far: 20, 34, 29, 30, 26, 21. Average 27.
- Instructors take grades from ALMS: the gradebook is read from Moodle, items are matched to assessments, and nothing is saved before the preview (#83, #84, decision 0013). The calculation engine is its own package (#54).
- Students get an email naming the PO that moved after new grades, only for POs they have seen on their profile (#52). Ctrl+K jumps to a course, a student or your own PO (#53). Locust results for the reporting endpoints (#50).
- The Render database was recreated from the Dec 2 backup on Dec 4 and now runs until Jan 3 (#82).
- Unplanned, after an audit of the app: demo files and scenarios, a class report with raw scores, safe production settings, a closed term gate, the head of department page with POs by term, weakest courses and a planned action, the Typst report template with CI PDFs (#57, planned for Sprint 7), a generated ER diagram, test coverage in CI (#130 to #133).
- Not done: #19 has the weak PO list and the action log on the head of department page, the email is missing. #51 and #55 were not started. #96 still has no real optical reader export. All four move to Sprint 7.

`main` tagged `sprint-6` when this lands.

## Sprint 7 (2026-12-10 to 2026-12-17): Closing the loop, exports and the user test

| # | Issue | Assignee | Points |
|---|---|---|---|
| [#19](https://github.com/rmz-oz/aculator/issues/19) | Weak PO alerts and improvement log | sarginyaren | 5 |
| [#51](https://github.com/rmz-oz/aculator/issues/51) | Elective suggestions | sarginyaren | 5 |
| [#55](https://github.com/rmz-oz/aculator/issues/55) | User test with five people | ranayilmazz | 3 |
| [#36](https://github.com/rmz-oz/aculator/issues/36) | Report export for the department | ranayilmazz | 5 |
| [#20](https://github.com/rmz-oz/aculator/issues/20) | Average and threshold methods side by side | ranayilmazz | 3 |
| [#96](https://github.com/rmz-oz/aculator/issues/96) | Optical reader export through the CSV import | esinsarialtin | 2 |
| [#56](https://github.com/rmz-oz/aculator/issues/56) | How aculator works page | rmz-oz | 5 |
| [#57](https://github.com/rmz-oz/aculator/issues/57) | Report template in Typst | rmz-oz | 2 |

### Planning (2026-12-10)

- Goal: the head gets an email when a PO falls under target and can download the PO results as PDF and Excel (#19, #36); a student sees which electives feed a weak PO (#51); five people try the app before the reports are written (#55).
- 30 points, near the average of 27: 15 already planned and 15 carried over (#19, #51, #55, #96). #57 was done in Sprint 6.
- Final reports and the demo rehearsal stay in Sprint 8 (#37, #38, #39).


### Review (2026-12-17)

- 17 of 30 planned points done. Velocity so far: 20, 34, 29, 30, 26, 21, 17. Average 25.
- The head of department and this term's instructors get an email when a PO falls under target, after the response is sent, in both languages (#19, #138, #139).
- A student with a PO under target sees the electives that feed it on their profile (#51, #137).
- "How aculator works" explains the calculation with one student's numbers, no sign in needed (#56). The Typst report template builds both PDFs in CI (#57, done in Sprint 6).
- Optical reader lists are read as the software writes them: tab or comma, Turkish headers, decimal comma (#136). #96 stays open until a real export is checked.
- Not done: #36, #20 and #55 were not started. #96 has no real optical reader export. All four move to Sprint 8.

`main` tagged `sprint-7` when this lands.

## Sprint 8 (2026-12-17 to 2026-12-24): Reports, the user test and the demo

| # | Issue | Assignee | Points |
|---|---|---|---|
| [#37](https://github.com/rmz-oz/aculator/issues/37) | CSE 321 final report | sarginyaren | 5 |
| [#38](https://github.com/rmz-oz/aculator/issues/38) | CSE 311 final report | ranayilmazz | 5 |
| [#39](https://github.com/rmz-oz/aculator/issues/39) | Demo rehearsal | rmz-oz | 2 |
| [#55](https://github.com/rmz-oz/aculator/issues/55) | User test with five people | ranayilmazz | 3 |
| [#36](https://github.com/rmz-oz/aculator/issues/36) | Report export for the department | ranayilmazz | 5 |
| [#20](https://github.com/rmz-oz/aculator/issues/20) | Average and threshold methods side by side | ranayilmazz | 3 |
| [#96](https://github.com/rmz-oz/aculator/issues/96) | Optical reader export through the CSV import | esinsarialtin | 2 |

### Planning (2026-12-17)

- Goal: both printed reports are ready on Dec 24 and the demo has been run twice on the deployed app before Dec 29 (#37, #38, #39).
- 25 points, at the average of 25: 12 already planned and 13 carried over (#36, #20, #55, #96).
- Report text freezes on Dec 20; after that only figures, numbers and typos change.

### Review (written 2026-12-29)

- 20 of 25 planned points done. By 24 December only #20 and #36 were ready (8 points, #147); #96, #38 and #37 (12 points) closed between 28 and 29 December, before the demo.
- Velocity: 20, 34, 29, 30, 26, 21, 17, 20. Average 24.6.
- Not done: #55, the user test with five people, and #39, the demo rehearsal.

`main` tagged `sprint-8` when this lands.
