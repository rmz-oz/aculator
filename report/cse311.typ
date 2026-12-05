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
#asks[The punchline and key ingredient of aculator; which tool held the backlog and how it was run.]

= Who did what, estimates and velocity
#asks[Each member's work by name; how difficulty was estimated; sprint length and count; velocity per sprint (docs/sprints.md, `scripts/sprint_stats.py`).]

= Contributions
#asks[Each member's contribution graph and the code frequency graph from GitHub Insights.]

= Branching model
#asks[Development, release and deployment branches; the ruleset on main.]

= CI and CD
#asks[The GitHub Actions YAML for CI and CD with summaries of their runs.]
#coverage("data/coverage.json")

= Getting Real
#asks[Principles adopted from Getting Real, each with its chapter name (docs/getting-real.md).]
