// Shared look of both final reports (#57): no cover page, team, members and
// repository at the top of page one, figures and code at 125%.
#let scale = 125%

#let report(course: "", title: "", team: "", members: (), repo: "", body) = {
  set document(title: course + ": " + title, author: members)
  set page(paper: "a4", margin: (x: 2.2cm, y: 2.2cm), numbering: "1")
  set text(font: "Schibsted Grotesk", size: 10.5pt, lang: "en", fill: rgb("#0D1117"))
  set par(justify: false, leading: 0.7em)
  set heading(numbering: "1.")
  show heading.where(level: 1): it => block(above: 1.6em, below: 0.8em, text(size: 15pt, weight: "bold", it))
  show heading.where(level: 2): it => block(above: 1.2em, below: 0.6em, text(size: 12pt, weight: "bold", it))
  show raw: set text(size: 9pt * 1.25)
  show link: set text(fill: rgb("#1D4ED8"))

  text(size: 9pt, fill: rgb("#5F646C"), course)
  v(-0.4em)
  text(size: 22pt, weight: "bold", title)
  v(0.2em)
  grid(
    columns: (auto, 1fr), column-gutter: 1em, row-gutter: 0.5em,
    text(fill: rgb("#5F646C"), "Team"), team,
    text(fill: rgb("#5F646C"), "Members"), members.join(", "),
    text(fill: rgb("#5F646C"), "Repository"), link(repo),
  )
  v(1em)
  body
}

// A figure at the readable size the report format asks for.
#let fig(path, caption, width: 100%) = figure(image(path, width: width), caption: caption)

// What a section must answer, from the report format; deleted once written.
#let asks(body) = block(inset: (left: 0.8em), stroke: (left: 2pt + rgb("#8A8F96")), text(fill: rgb("#5F646C"), body))
