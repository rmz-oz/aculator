// Shared look of both final reports, in the language of the mid semester report:
// no cover page, team, members and repository on top of page one, text in figures 9pt or larger.
#let blue = rgb("#1D4ED8")
#let tint = rgb("#E8EDFC")
#let ink = rgb("#0D1117")
#let grey = rgb("#5B6270")
#let hair = rgb("#C9CED6")
#let pale = rgb("#B3B9C4")
#let zebra = rgb("#F4F5F7")
#let W = 482pt // text width

#let report(course: "", team: "", members: (), repo: "", body) = {
  set document(title: course + ", final report: aculator", author: members)
  set page(
    paper: "a4", margin: (left: (595.28pt - W) / 2, right: (595.28pt - W) / 2, top: 1.7cm, bottom: 1.75cm),
    footer: context {
      set text(size: 8.5pt, fill: grey)
      grid(columns: (1fr, auto), [aculator, #course], counter(page).display("1 / 1", both: true))
    },
  )
  set text(font: "Schibsted Grotesk", size: 10pt, lang: "en", fill: ink)
  set par(justify: false, leading: 0.62em, spacing: 0.95em)
  set list(marker: text(fill: blue, "•"), indent: 0pt, body-indent: 0.6em, spacing: 0.62em)
  set heading(numbering: "1")
  show heading.where(level: 1): it => block(above: 2em, below: 1em, sticky: true, text(size: 14pt, weight: "bold")[
    #text(fill: blue)[Section #counter(heading).display()]#h(0.55em)#it.body])
  show heading.where(level: 2): it => block(above: 1.5em, below: 0.75em, sticky: true, text(size: 11pt, weight: "bold", it.body))
  set raw(theme: none)
  show raw.where(block: true): set text(size: 9pt * 1.25)
  show raw.where(block: false): set text(size: 1.1em)
  show link: set text(fill: blue)
  set figure(gap: 0.9em)
  show figure: set block(above: 1.4em, below: 1.5em)
  show figure.caption: it => align(left, block(width: 100%, text(size: 9pt, fill: grey)[
    #text(weight: "bold", fill: ink)[#it.supplement #context it.counter.display(it.numbering).] #it.body]))

  grid(
    columns: (1fr, auto), align: (left + bottom, right + bottom),
    image("logo.svg", width: 150pt),
    text(size: 9.5pt, fill: grey)[Final project report \ Acıbadem University, Fall 2026],
  )
  v(0.5em)
  text(size: 19pt, weight: "bold", fill: blue, course)
  v(-0.55em)
  text(weight: "bold", [Team #team])
  linebreak()
  members.join(", ")
  linebreak()
  link("https://" + repo, repo)
  v(0.3em)
  body
}

// Table without boxes: header in grey, every other row on a light ground.
#let tbl(columns: (), align: left, size: 9.4pt, inset: (x: 6pt, y: 4.2pt), header: (), breakable: false, ..cells) = block(
  breakable: breakable, above: 1.1em, below: 1.2em, {
    set text(size: size)
    set par(leading: 0.5em)
    table(
      columns: columns, align: align, stroke: none, inset: inset,
      fill: (_, y) => if y > 0 and calc.odd(y) { zebra },
      table.header(..header.map(h => text(fill: grey, h))),
      ..cells,
    )
  },
)

// A code excerpt with its file name on top.
#let code(title, body) = block(width: 100%, breakable: false, above: 1.1em, below: 1.2em, {
  block(below: 0.55em, text(size: 9.4pt, title))
  block(width: 100%, fill: zebra, inset: (x: 9pt, y: 8pt), radius: 3pt, { set par(leading: 0.46em); body })
})

// --- drawing helpers, coordinates from the top left ---
#let at(x, y, w, body, a: center) = place(dx: x, dy: y, box(width: w, align(a, body)))
#let label(x, y, body, size: 9pt, fill: grey, weight: "regular") = place(dx: x, dy: y, text(size: size, fill: fill, weight: weight, body))
#let bez(a, b, stroke: 1pt + ink) = {
  let m = (a.at(0) + b.at(0)) / 2
  place(curve(stroke: stroke, curve.move(a), curve.cubic((m, a.at(1)), (m, b.at(1)), b)))
}
// A line through right angles with round corners; `arrow` puts a head on its end.
#let route(color: grey, dash: none, arrow: false, width: 0.9pt, r: 4pt, ..pts) = {
  let p = pts.pos()
  let toward(a, b) = { // the point r before b, coming from a
    let (dx, dy) = (b.at(0) - a.at(0), b.at(1) - a.at(1))
    let len = calc.max(calc.abs(dx.pt()), calc.abs(dy.pt())) * 1pt
    let k = calc.min(r / len, 0.5)
    (b.at(0) - dx * k, b.at(1) - dy * k)
  }
  let parts = (curve.move(p.at(0)),)
  for i in range(1, p.len() - 1) {
    parts.push(curve.line(toward(p.at(i - 1), p.at(i))))
    parts.push(curve.quad(p.at(i), toward(p.at(i + 1), p.at(i))))
  }
  parts.push(curve.line(p.last()))
  place(curve(stroke: (paint: color, thickness: width, dash: dash), ..parts))
  if arrow {
    let (ax, ay) = p.at(-2)
    let (bx, by) = p.at(-1)
    let s = 3.2pt
    let tri = if ax == bx { let d = if by > ay { -2 * s } else { 2 * s }; ((-s, d), (s, d)) } else { let d = if bx > ax { -2 * s } else { 2 * s }; ((d, -s), (d, s)) }
    place(polygon(fill: color, (bx, by), ..tri.map(t => (bx + t.at(0), by + t.at(1)))))
  }
}
// A part of the system: kind in small blue capitals, name, what it does.
#let part(x, y, w, h, kind, name, body, dash: none, color: ink, fill: white) = place(dx: x, dy: y, box(
  width: w, height: h, stroke: (paint: color, thickness: 1pt, dash: dash), fill: fill, inset: (x: 7pt, y: 6.5pt), {
    set par(leading: 0.45em, spacing: 0.5em)
    text(size: 7.6pt, weight: "bold", fill: blue, tracking: 0.5pt, upper(kind))
    linebreak()
    text(size: 10.4pt, weight: "bold", name)
    linebreak()
    text(size: 9pt, fill: grey, body)
  },
))
