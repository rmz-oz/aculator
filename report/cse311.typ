#import "template.typ": report, fig, asks
#import "coverage.typ": coverage

#show: report.with(
  course: "CSE 311 Software Engineering, final report",
  title: "aculator",
  team: "Django Unchained",
  members: ("Yaren Sargın", "Esin Sarıaltın", "Rana İlgi Yılmaz", "Ramiz Özdemir"),
  repo: "https://github.com/rmz-oz/aculator",
)

= Punchline and backlog
Aculator transforms course grades into Learning
Outcome (LO) and Program Outcome (PO) scores,
helping departments evaluate student achievement
and identify areas for improvement.

The key ingredient is the weighted calculation
of outcome scores using assessment grades,
LO-PO mappings and ECTS weights.

The backlog was managed using GitHub Projects,
set up by Ramiz and managed by Rana as the product
owner. Tasks were assigned through GitHub Issues,
estimated using planning poker and story points,
and organized into weekly sprints.

= Who did what, estimates and velocity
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

Difficulty was estimated through planning poker
and recorded using story points.

The project consisted of eight one-week sprints.

#table(
  columns: 3,
  [*Sprint*], [*Planned*], [*Completed*],
  [1], [22], [20],
  [2], [34], [34],
  [3], [29], [29],
  [4], [28], [30],
  [5], [33], [26],
  [6], [36], [21],
  [7], [30], [17],
  [8], [25], [8 (provisional)],
)

The average velocity of the first seven sprints
was 25.3 story points. Sprint 8 has not been
officially finalized.

= Contributions
GitHub Insights was used to examine individual
contributions and repository code frequency.

#table(
  columns: 4,
  [*Contributor*], [*Commits*], [*Additions*], [*Deletions*],
  [Ramiz], [73], [43716], [3328],
  [Esin], [17], [6667], [372],
  [Yaren], [12], [4424], [143],
  [Rana], [7], [4110], [564],
)

Commit counts reflect repository activity rather
than individual productivity or task difficulty.
#fig("data/commits.png", [Overall commit activity.])

#fig("data/ramiz.png", [Ramiz Özdemir's contributions.])

#fig("data/esin.png", [Esin Sarıaltın's contributions.])

#fig("data/yaren.png", [Yaren Sargın's contributions.])

#fig("data/yaren2.png", [Yaren Sargın's additional contributions.])

#fig("data/rana.png", [Rana İlgi Yılmaz's contributions.])

#fig("data/code-frequency.png", [Weekly code additions and deletions.])
= Branching model
The team followed GitHub Flow.

Short-lived feature and fix branches were created
from main. Changes were submitted through pull
requests, reviewed by teammates and squash-merged
after successful CI checks.

There were no separate long-lived development
or release branches. The main branch was also
the deployment branch.

The main branch ruleset included:

- Restricting branch deletion.
- Blocking force pushes.
- Requiring pull requests.
- Requiring at least one approval.
- Requiring conversation resolution.
- Requiring the test status check to pass.
= CI and CD
Continuous Integration was implemented using
GitHub Actions. The CI workflow runs on pull
requests and pushes to main.

It uses Python 3.12 and PostgreSQL 16, performs
linting, migration checks, automated tests,
coverage analysis and Playwright browser tests.

Continuous Deployment runs after successful CI
on main. A Docker image is built, pushed to
GitHub Container Registry and deployed to Render.

The latest verified CI run (233) succeeded
in 3 minutes and 30 seconds.

The latest verified deployment run (73)
succeeded in 2 minutes and 49 seconds.

#let compact-yaml(path) = raw(
  read(path).split("\n").filter(
    line => line.trim() != "" and
    not line.trim().starts-with("#")
  ).join("\n"),
  lang: "yaml",
  block: true,
)

#compact-yaml("../.github/workflows/ci.yml")

#compact-yaml("../.github/workflows/deploy.yml")
#coverage("data/coverage.json")

= Getting Real
The following Getting Real principles were
applied throughout the project:

- *Fix Time and Budget, Flex Scope:* Fixed deadlines
  and weekly sprints while adjusting project scope.

- *Have an Enemy:* Studied existing CO-PO software
  and improved its limitations.

- *Make Opinionated Software:* Adopted a clear
  weighting approach using ECTS and LO-PO levels.

- *Race to Running Software:* Delivered a working
  Django application during the first sprint.

- *Less Mass:* Used Django templates instead of
  a separate frontend framework.

- *Embrace Constraints:* Prioritized features
  according to team size and available time.

- *Don't Do Dead Documents:* Maintained decision
  notes and regeneratable architecture diagrams.

- *Meetings Are Toxic:* Used GitHub Discussions
  for design decisions and limited meetings.

- *Seek and Celebrate Small Victories:* Delivered
  small increments through issue-linked pull requests.

- *Use Real Words:* Used meaningful example data
  instead of placeholder content.
