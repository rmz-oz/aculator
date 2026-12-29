
#import "template.typ": report, fig
#import "coverage.typ": coverage

#show: report.with(
  course: "CSE 311 Software Engineering, final report",
  title: "aculator",
  team: "Django Unchained",
  members: ("Yaren Sargın", "Esin Sarıaltın", "Rana İlgi Yılmaz", "Ramiz Özdemir"),
  repo: "https://github.com/rmz-oz/aculator",
)

#show raw: set par(leading: 0.3em)

#let workflow(path) = read(path).split("\n").filter(line => line.trim() != "" and not line.trim().starts-with("#"))
#let ci = workflow("../.github/workflows/ci.yml")
#let deploy = workflow("../.github/workflows/deploy.yml")

= Punchline and backlog

Aculator transforms course grades into Learning Outcome (LO) and Program Outcome (PO) scores, helping departments evaluate student achievement and identify areas for improvement.

The key ingredient is the weighted calculation of outcome scores using assessment grades, LO-PO mappings and ECTS weights.

The backlog was managed using GitHub Projects, set up by Ramiz and managed by Rana as the product owner. Tasks were assigned through GitHub Issues, estimated using planning poker and story points, and organized into weekly sprints.

= Who did what, estimates and velocity

- *Yaren Sargın:* Database design, ER diagram, fake data generation, materialized views, database partitioning, performance measurements, load testing, elective suggestions and weak PO alerts.

- *Esin Sarıaltın:* Core models, LO and PO calculation, grade import, grade history, API development, Moodle integration and calculation engine.

- *Rana İlgi Yılmaz:* Product ownership, backlog management, frontend development, student profile, course reports, accessibility and bilingual interface.

- *Ramiz Özdemir:* Team leadership, software architecture, CI/CD, deployment, permissions, database backups and report templates.

Difficulty was estimated through planning poker and recorded using story points.

The project consisted of eight one-week sprints.

#table(
  columns: (auto, auto, auto),
  inset: 5pt,
  [*Sprint*], [*Planned*], [*Completed*],
  [1], [22], [20],
  [2], [34], [34],
  [3], [29], [29],
  [4], [28], [30],
  [5], [33], [26],
  [6], [36], [21],
  [7], [30], [17],
  [8], [25], [25],
)

The average velocity across all eight sprints was 25.25 story points per sprint.

#pagebreak(weak: true)
#set page(margin: (x: 2.9cm, y: 1cm))

= Contributions

GitHub Insights was used to examine individual contributions and repository code frequency.

#table(
  columns: (auto, auto, auto, auto),
  inset: 5pt,
  [*Contributor*], [*Commits*], [*Additions*], [*Deletions*],
  [Ramiz], [73], [43716], [3328],
  [Esin], [17], [6667], [372],
  [Yaren], [12], [4424], [143],
  [Rana], [7], [4110], [564],
)

Yaren Sargın contributed using two GitHub accounts (sarginyaren and YarenSargin). Their contributions are combined in the table but displayed separately in the figures.

Commit counts reflect repository activity rather than individual productivity or task difficulty.

#fig("data/cse311-charts/ramiz.png", [Ramiz Özdemir’s contributions.], width: 125%)

#fig("data/cse311-charts/esin.png", [Esin Sarıaltın’s contributions.], width: 125%)

#fig("data/cse311-charts/yaren.png", [Yaren Sargın’s contributions (sarginyaren).], width: 125%)

#fig("data/cse311-charts/yaren2.png", [Yaren Sargın’s second account contributions (YarenSargin).], width: 125%)

#pagebreak(weak: true)

#fig("data/cse311-charts/rana.png", [Rana İlgi Yılmaz’s contributions.], width: 125%)

#fig("data/cse311-charts/code-frequency.png", [Weekly code additions and deletions.], width: 125%)

= Branching model

The team followed GitHub Flow.

Short-lived feature and fix branches were created from main. Changes were submitted through pull requests, reviewed by teammates and squash-merged after successful CI checks.

There were no separate long-lived development or release branches. The main branch was also the deployment branch.

The main ruleset restricted branch deletion and force pushes, required pull requests with at least one approval and conversation resolution, and required the test status check to pass.

#pagebreak(weak: true)
#set page(margin: (x: 2.2cm, y: 2.2cm))

= CI and CD

Continuous Integration was implemented using GitHub Actions. The CI workflow runs on pull requests and pushes to main.

It uses Python 3.12 and PostgreSQL 16, performs linting, migration checks, automated tests, coverage analysis and Playwright browser tests.

Continuous Deployment runs after successful CI on main. A Docker image is built, pushed to GitHub Container Registry and deployed to Render.

The latest verified CI run (233) succeeded in 3 minutes and 30 seconds.

The latest verified deployment run (73) succeeded in 2 minutes and 49 seconds.

#raw(ci.slice(0, 44).join("\n"), lang: "yaml", block: true)

#pagebreak(weak: true)

#raw(ci.slice(44, 98).join("\n"), lang: "yaml", block: true)

#pagebreak(weak: true)

#raw(ci.slice(98).join("\n"), lang: "yaml", block: true)

#raw(deploy.slice(0, 40).join("\n"), lang: "yaml", block: true)

#pagebreak(weak: true)

#raw(deploy.slice(40).join("\n"), lang: "yaml", block: true)

#coverage("data/coverage.json")

#pagebreak(weak: true)

= Getting Real

The following principles from #link("https://basecamp.com/gettingreal")[Getting Real] (37signals) were applied in aculator, as recorded in the project's Getting Real log. Planned principles are excluded.

#block[
  #set text(size: 10pt)
  #set par(leading: 0.48em)
  #table(
    columns: (31%, 47%, 22%),
    align: left + top,
    stroke: (x: none, y: 0.35pt + rgb("#BEC5CC")),
    inset: (x: 4pt, y: 5pt),
    fill: (x, y) => if y == 0 { rgb("#F3F4F6") },

    table.header(
      [*Chapter*],
      [*What we did*],
      [*Where*],
    ),

    [*7. Fix Time and Budget, Flex Scope*],
    [Fixed the 12 Nov mid-semester and 29 Dec demo dates and one-week sprints. Scope was adjusted; the animated character remained optional.],
    [milestones, \#40],

    [*8. Have an Enemy*],
    [Compared an existing Django CO-PO tool (IJERT 2025) and avoided its intermediate rounding and course-bound LOs.],
    [decisions 0002, 0003],

    [*20. Make Opinionated Software*],
    [Chose one weighting approach: 1-to-5 LO-PO levels and ECTS across courses, rather than a settings page with every option.],
    [decision 0004],

    [*29. Race to Running Software*],
    [The first PR delivered a running Django app on PostgreSQL with CI; deployment came in the first sprint, before any feature.],
    [\#23, \#30],

    [*10. Less Mass*],
    [Used server-rendered Django templates instead of a separate React app: one language, one repository and one deployment.],
    [grading/templates],

    [*13. Embrace Constraints*],
    [With four people and eight weeks, divided features into basic, recommended and ambitious sets and selected the recommended scope.],
    [\#41 to \#57],

    [*60. Don't Do Dead Documents*],
    [Used short decision notes rather than a functional specification; kept the architecture diagram in D2 so it could be regenerated.],
    [docs/decisions, docs/architecture.d2],

    [*38. Meetings Are Toxic*],
    [Resolved design questions through GitHub Discussions; limited meetings to 30 minutes for planning.],
    [Discussion \#21],

    [*39. Seek and Celebrate Small Victories*],
    [Merged small, issue-linked pull requests regularly so progress was delivered in manageable increments.],
    [closed PRs],

    [*62. Use Real Words*],
    [Used the real Elif example numbers from the guidelines in mock-ups rather than placeholder text.],
    [\#41],
  )
]

#text(size: 9pt)[Source: #link("https://github.com/rmz-oz/aculator/blob/main/docs/getting-real.md")[docs/getting-real.md]. Chapter titles and references follow the project log.]
