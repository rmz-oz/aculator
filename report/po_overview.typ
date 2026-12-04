// Program outcomes by term and the department's planned actions, from
// `manage.py report_data` (MÜDEK closing the loop).
#let po_overview(path) = {
  let data = json(path)
  let fmt(v) = if v == none { "" } else {
    let s = str(calc.round(v, digits: 1))
    if s.contains(".") { s } else { s + ".0" }
  }
  let shown(v) = if v != none and v < data.target { text(fill: rgb("#C21F32"), fmt(v)) } else { fmt(v) }
  table(
    columns: (auto, auto) + data.terms.map(_ => auto),
    align: (left,) + (right,) * (1 + data.terms.len()),
    stroke: none,
    inset: (x: 6pt, y: 5pt),
    fill: (_, y) => if calc.odd(y) { rgb("#F5F6F7") },
    table.header(..(([PO], [Department]) + data.terms.map(t => [#t])).map(c => text(fill: rgb("#5F646C"), c))),
    ..data.outcomes.map(o => if o.mean == none {
      ([#o.code], table.cell(colspan: 1 + data.terms.len(), align: right, text(fill: rgb("#5F646C"))[no course measures it]))
    } else { ([#o.code], shown(o.mean)) + o.terms.map(shown) }).flatten(),
  )
  text(size: 9pt, fill: rgb("#5F646C"))[Red is below #data.target.]

  let acted = data.outcomes.filter(o => o.action != none)
  if acted.len() > 0 {
    heading(level: 2, numbering: none)[Planned actions]
    for o in acted {
      block(below: 1em)[
        *#o.code* #o.description \
        #o.action.text \
        #text(size: 9pt, fill: rgb("#5F646C"))[Written #o.action.written#if o.action.by != "" [ by #o.action.by]#if o.action.mean_then != none [, when the mean was #fmt(o.action.mean_then)]; now #fmt(o.mean).#if o.weakest.len() > 0 [ Lowest courses last term: #o.weakest.map(c => c.course + " " + fmt(c.mean)).join(", ").]]
      ]
    }
  }
}
