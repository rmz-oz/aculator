// Test coverage from CI (data/coverage.json, written by scripts/coverage_summary.py).
// CI replaces the committed file with its own run's numbers before building.
#let coverage(path) = {
  let data = json(path)
  let pct(value) = str(calc.round(value, digits: 1)) + "%"
  [Line and branch coverage of #data.tests tests and the demo file check: *#pct(data.total)* (#data.date).]
  v(0.4em)
  table(
    columns: (1fr, auto, auto),
    stroke: none,
    inset: (x: 0.6em, y: 0.35em),
    align: (left, right, right),
    table.hline(stroke: 0.6pt + rgb("#8A8F96")),
    text(fill: rgb("#5F646C"), [Area]), text(fill: rgb("#5F646C"), [Lines and branches]), text(fill: rgb("#5F646C"), [Covered]),
    table.hline(stroke: 0.4pt + rgb("#C9CCD1")),
    ..data.areas.map(a => (a.name, str(a.size), pct(a.percent))).flatten(),
    table.hline(stroke: 0.6pt + rgb("#8A8F96")),
  )
}
