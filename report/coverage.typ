#import "template.typ": tbl
// Test coverage from CI (data/coverage.json, written by scripts/coverage_summary.py).
// CI replaces the committed file with its own run's numbers before building.
#let coverage(path) = {
  let data = json(path)
  let pct(value) = str(calc.round(value, digits: 1)) + "%"
  [*Test coverage.* #data.tests unit tests cover *#pct(data.total)* of lines and branches (#data.date).]
  tbl(
    columns: (1fr, auto, auto), align: (left, right, right),
    header: ([Area], [Lines and branches], [Covered]),
    ..data.areas.map(a => (a.name, str(a.size), pct(a.percent))).flatten(),
  )
}
