// The use cases of the three roles (CSE 311, section 1).
#import "template.typ": *
#let cases = (
  ("Student", ([See own outcome scores], [Ask which grades made a score], [Try what a higher mark changes])),
  ("Instructor", ([Set up a course from its syllabus], [Read exam papers with a phone], [Type or import marks], [Say which question measures what], [Compare the class with its target])),
  ("Head of department", ([See every outcome by term], [Write an action for a weak outcome], [Remind an instructor of late marks], [Download the accreditation file])),
)
#let person(x, y) = {
  let s = 1.3pt + ink
  place(dx: x - 5pt, dy: y - 17pt, circle(radius: 5pt, stroke: s))
  for (a, b) in (((0, -7), (0, 7)), ((-9, -2), (9, -2)), ((0, 7), (-7, 17)), ((0, 7), (7, 17))) {
    place(line(start: (x + a.at(0) * 1pt, y + a.at(1) * 1pt), end: (x + b.at(0) * 1pt, y + b.at(1) * 1pt), stroke: s))
  }
}
#let use-cases() = {
  let step = 16pt
  let (ox, ow) = (116pt, 214pt)
  let gap = 6pt
  let sum = cases.map(c => c.at(1).len()).sum()
  let H = sum * step + 2 * gap + 16pt
  box(width: W, height: H, {
    place(dx: ox - 14pt, rect(width: ow + 28pt, height: H, stroke: 0.8pt + grey, fill: zebra, radius: 4pt))
    let y = 8pt
    let mid = (:)
    for (name, list) in cases {
      let cy = y + list.len() * step / 2
      for (i, c) in list.enumerate() {
        let ry = y + i * step + step / 2
        bez((56pt, cy), (ox, ry), stroke: 0.9pt + grey)
        place(dx: ox, dy: ry - 7pt, box(width: ow, height: 14pt, radius: 7pt, stroke: 0.9pt + ink, fill: white, align(center + horizon, text(size: 9pt, c))))
        mid.insert(repr(c), ry)
      }
      person(44pt, cy - 4pt)
      at(-6pt, cy + 16pt, 100pt, text(size: 9pt, weight: "bold", name))
      y += list.len() * step + gap
    }
    let r = ox + ow
    let sys(yy, name, sub) = place(dx: r + 62pt, dy: yy - 16pt, box(width: W - r - 62pt, height: 32pt, stroke: 0.9pt + ink, fill: white, inset: 5pt, align(left + horizon, { set par(leading: 0.4em); text(size: 9pt)[#text(weight: "bold", name) \ #text(fill: grey, sub)] })))
    let link(c, yy) = bez((r, mid.at(repr(c))), (r + 62pt, yy), stroke: 0.9pt + blue)
    let (a, b, c) = (42pt, 90pt, 180pt)
    link([Ask which grades made a score], a); link([Set up a course from its syllabus], a); link([Read exam papers with a phone], a)
    link([Type or import marks], b)
    link([Remind an instructor of late marks], c)
    sys(a, "LLM API", "reads and answers"); sys(b, "ALMS", "gradebook"); sys(c, "Calendar", "of that instructor")
  })
}
