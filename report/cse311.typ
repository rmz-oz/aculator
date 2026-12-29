#import "template.typ": *
#import "coverage.typ": coverage
#import "charts.typ": flow, points, velocity, member, frequency, branches, pipeline
#import "use_cases.typ": use-cases

#show: report.with(
  course: "CSE 311 Software Engineering",
  team: "Django Unchained",
  members: ("Ramiz Özdemir", "Esin Sarıaltın", "Yaren Sargın", "Rana İlgi Yılmaz"),
  repo: "github.com/rmz-oz/aculator",
)

= Punchline, key ingredient and backlog
*Punchline.* aculator turns the grades a department already has into program outcome scores for every student, and every score can be followed back to the grades behind it.

*Key ingredient.* Two layers of weighted averages: grades make the learning outcomes (LO) of a course, and learning outcomes make the eleven program outcomes (PO) of the department. Across courses, scores are weighted by ECTS credits. Nothing is rounded in between.
// decisions 0003 and 0004

#figure(flow(), kind: image, caption: [The worked example of the project guidelines. Numbers on the lines are weights. Program outcome 1 is (86.0 × 1.0 + 82.86 × 0.5) / 1.5 = 84.95, shown as 85.0.])

*Backlog.* The first backlog came out of a planning meeting on 29 October. We ran it on GitHub: one issue per task, one milestone per sprint, and a GitHub Projects board kept by Rana as product owner. All 70 issues are closed; the last ones, among them the demo rehearsal (\#39) and the user test (\#55), on 29 December. The decisions we keep are 16 short notes in `docs/decisions/`.
// 21 issues on 29 October; 66 closed on 28 December; #37 and #40 on 29 December

#figure(use-cases(), kind: image, caption: [What each role does. Blue lines go to a service outside aculator or to another person's page. Every role also has the calendar, the syllabuses and Ada, the assistant.])

= Division of work, difficulty and velocity
We split the work by role in the first planning meeting. Every issue in a sprint has one owner.

#tbl(
  columns: (96pt, 1fr), align: (left, left), header: ([Member], [Carried out]),
  [*Ramiz Özdemir*], [Project setup, CI and deployment (\#23, \#30), roles (\#68), page frame, browser tests (\#90), score explanations (\#97), backups (\#99), grade partitions (\#113), score tables (\#115), makeup exams (\#120), Bologna catalogue (\#121), score emails (\#128), search (\#129), department page (\#131), reading papers with a phone (\#143 to \#145), calendar, mark sheet, accreditation file, MÜDEK page and Ada],
  [*Esin Sarıaltın*], [Core models (\#26), LO and PO calculation (\#71, \#78), property tests (\#91), grade import from CSV and Excel (\#92, \#110), evidence levels (\#95), grade history (\#109), read only API (\#119), calculation engine as a package (\#124), ALMS grades (\#125), optical reader lists (\#136)],
  [*Yaren Sargın*], [ER diagram (\#64), generated data (\#66), materialized views (\#74, \#114), size and index measurements (\#94), term on every grade (\#112), load tests (\#127), elective suggestions (\#137), alerts for weak outcomes (\#138), CSE 311 report draft (\#150)],
  [*Rana İlgi Yılmaz*], [Project board, sprint notes and sketches (\#63, \#76), course report page (\#75), sign in and student profile (\#93), accessibility checks (\#111), Turkish and English interface (\#118), class threshold and department export (\#147), CSE 321 report draft (\#149)],
)

*Difficulty.* We estimated with planning poker: story points 1, 2, 3, 5 and 8, written on the issue as a label. An 8 usually meant splitting the issue.

*Sprints.* One week each, Thursday to Thursday, from 29 October to 24 December. We completed eight.

*Velocity.* The eight sprints finished 197 points, *24.6 points per sprint* on average.
// scripts/sprint_stats.py: 20, 34, 29, 30, 26, 21, 17; Sprint 8: #20, #36, #38, #96 = 15, and #37 = 5 with the report
// planned: docs/sprints.md; points by label: gh api issues

#grid(
  columns: (170pt, 1fr), column-gutter: 30pt,
  figure(points((("1 pt", 9), ("2 pt", 16), ("3 pt", 22), ("5 pt", 18), ("8 pt", 2))), caption: [Issues per story point value.]),
  figure(velocity(((22, 20), (34, 34), (29, 29), (28, 30), (33, 26), (36, 21), (30, 17), (25, 20))), caption: [Points planned (grey) and done (blue) in each sprint.]),
)

We also did work that had no points, such as the department page. It is not in the velocity, and it is one reason why Sprint 6 looks slow. In Sprint 7 three issues were not started. Sprint 8 counts 12 points that we closed after 24 December, and leaves out the 5 points of the user test and the demo rehearsal.
// docs/sprints.md, reviews of Sprint 5 to 7

= GitHub activity
#figure(
  grid(
    columns: (1fr, 1fr), column-gutter: 26pt, row-gutter: 12pt, align: left,
    member("Ramiz Özdemir", "rmz-oz"), member("Esin Sarıaltın", "esinsarialtin"),
    member("Yaren Sargın", "sarginyaren"), member("Rana İlgi Yılmaz", "ranayilmazz"),
  ),
  caption: [Contributors: commits to `main` per week until 29 December, one scale for all four. Same data as the Contributors tab. GitHub counts a squashed commit once for its author and once for every co-author.],
)
#figure(frequency(), kind: image, caption: [Code frequency: lines added (blue) and removed (grey) per week. The week of 13 December has 10,102 lines of a QR library that we keep in the repository.])

= Branching model
We used *GitHub Flow*: a short branch from `main` for each issue, one pull request, a squash merge, and the branch is deleted.

#figure(branches(), kind: image, caption: [Life of a branch. The name says the type and the issue.])

- *Development branch:* none. For four people and one week sprints, a second long lived branch would only add merges.
- *Release branch:* none. The end of a sprint is a tag on `main`, such as `sprint-7`.
- *Deployment branch:* `main` itself. What is on `main` is what runs. Going back means deploying the image of an older commit.

A ruleset protects `main`: no direct or forced push, one approval, every review thread resolved and the `test` job green. The repository admin can merge without the approval; 35 of the 75 pull requests merged by 28 December have one. Half of the 75 were merged within two hours.
// gh api rulesets/24973065; reviews with state APPROVED; median 1.9 hours

= CI and CD
#figure(pipeline(), kind: image, caption: [From a push to the running site. Every arrow runs by itself, except the review.])

Four workflows are in `.github/workflows/`. The excerpts below keep the main steps.

#code([*CI*, `ci.yml`, the `test` job])[```yaml
on:
  push:
    branches: [main]
  pull_request:
jobs:
  test:
    services:
      postgres:
        image: postgres:16       # ports and health check left out
    steps:
      - uses: actions/checkout@v7
      - run: pip install -r requirements-dev.txt
      - run: python manage.py compilemessages
      - run: ruff check .
      - run: python manage.py makemigrations --check --dry-run
      - name: Run tests (fail if none ran)
        run: |
          set -o pipefail
          coverage run manage.py test 2>&1 | tee test.log
          grep -qE "^Ran [1-9][0-9]* test" test.log
```]

#code([*CD*, `deploy.yml`, starts when CI has passed on `main`])[```yaml
on:
  workflow_run:
    workflows: [CI]
    types: [completed]
    branches: [main]
jobs:
  deploy:
    if: github.event.workflow_run.conclusion == 'success' && ...
    steps:
      - uses: docker/build-push-action@v7
        with:
          push: true
          tags: |
            ${{ env.IMAGE }}:latest
            ${{ env.IMAGE }}:sha-${{ env.SHA }}
      - name: Trigger Render deploy
        run: curl -fsS -X POST "$HOOK&imgURL=..."
      - name: Wait for the new version
        run: |
          for i in $(seq 1 30); do
            live=$(curl -fsS "$APP_URL/healthz/" |
              jq -r .version || true)
            [ "$live" = "$SHA" ] && echo "live: $live" && exit 0
            sleep 10
          done
          echo "$SHA not live after 5 minutes"; exit 1
```]

#code([*Backup*, `backup.yml`, every night])[```yaml
on:
  schedule:
    - cron: "0 0 * * *"          # 03:00 Istanbul
jobs:
  backup:
    steps:
      - run: sh scripts/backup.sh "$DATABASE_URL" backup
      - uses: actions/upload-artifact@v7     # encrypted, 30 days
  restore-test:
    needs: backup
    steps:
      - run: sh scripts/restore.sh backup/*.dump.gpg "$DATABASE_URL"
      - run: python manage.py migrate --check
```]

== What the runs show
#tbl(
  columns: (auto, 1fr, auto, auto, auto, auto),
  align: (left, left, right, right, right, right),
  header: ([Workflow], [Runs on], [Runs], [Passed], [Failed], [Median]),
  [CI], [every pull request and `main`], [242], [222], [20], [106 s],
  [Deploy], [green CI on `main`], [73], [69], [4], [81 s],
  [Image], [pull requests that change the Docker image], [64], [62], [2], [55 s],
  [Backup], [every night], [43], [42], [1], [87 s],
)
// gh run list, 2026-12-29 02:12, last attempt of each run; median of updatedAt - startedAt over successful runs

- *All 20 failed CI runs were on pull requests,* none on `main`. The last three were build errors in the drafts of these reports, found by the `report` job.
- *One change, end to end.* Pull request \#147 reached `main` on 25 December. CI ran 432 unit and 40 browser tests in 3.5 minutes, and the new commit was live 2 minutes 45 seconds later.
- *The 4 failed deploys and the failed backup* were on 3 and 4 December, when the free database had expired. The wait step gave up after five minutes and turned the run red. We recreated the database from the backup of 2 December.
- *The backup of 28 December* was restored into an empty PostgreSQL 16: 42 tables and views, identical to the source.
// CI 51677958486 22:24:59 to 22:28:29; Deploy 51678427431, live 22:31:15; Backup run of 2026-12-28; docs/sprints.md Sprint 6

#coverage("data/coverage.json")

#block(breakable: false)[
= Getting Real
Principles we used from _Getting Real_ by 37signals, with the chapter each one comes from.
// docs/getting-real.md; chapter 48: #42, #95

#tbl(
  columns: (150pt, 1fr), inset: (x: 6pt, y: 4pt),
  header: ([Chapter], [What we did]),
  [*7. Fix Time and Budget, Flex Scope*], [The two demo dates and one week sprints were fixed, so scope moved. The animated character waited until the end and became Ada.],
  [*8. Have an Enemy*], [The closest existing tool (a Django CO-PO tool, IJERT 2025) rounds between steps and ties outcomes to a course. We do neither.],
  [*10. Less Mass*], [Django templates instead of a separate front end: one language, one repository, one deploy.],
  [*13. Embrace Constraints*], [Four people and eight weeks. Of a plain, a recommended and an ambitious version of each feature, we took the middle one.],
  [*20. Make Opinionated Software*], [One way to weight outcomes, instead of a page of settings.],
  [*29. Race to Running Software*], [The first code we merged was a running app with CI. It was online in the first sprint.],
  [*38. Meetings Are Toxic*], [How to weight courses was settled in writing (Discussion \#21). Meetings were 30 minutes, for planning.],
  [*39. Seek and Celebrate Small Victories*], [Small pull requests that close one issue, so something was merged almost every day.],
  [*48. Three State Solution*], ["Not enough evidence" is a state of its own, apart from a score or no data.],
  [*60. Don't Do Dead Documents*], [No functional specification. Short decision notes, and class and table diagrams generated from the code.],
  [*62. Use Real Words*], [Sketches used the worked example of the guidelines.],
)
]
