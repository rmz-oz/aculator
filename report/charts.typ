// Figures of the CSE 311 report. GitHub numbers: data/github_stats.json.
#import "template.typ": *
#let stats = json("data/github_stats.json")
#let thousands(n) = { let s = str(n); if s.len() > 3 { s.slice(0, s.len() - 3) + "," + s.slice(s.len() - 3) } else { s } }
#let day(w) = str(int(w.slice(8, 10))) + " " + ("10": "Oct", "11": "Nov", "12": "Dec").at(w.slice(5, 7))
#let bar(x, base, w, h, fill: blue) = if h > 0pt { place(dx: x, dy: base - h, rect(width: w, height: h, fill: fill, radius: (top: 1.5pt))) }

// The worked example of the project guidelines, from grades to outcomes.
#let flow() = box(width: W, height: 140pt, {
  let (x1, x2, x3) = (62pt, 241pt, 420pt)
  let (y1, y2) = (42pt, 106pt)
  let line = 1.4pt + ink
  for (a, b) in (((x1, y1), (x2, y1)), ((x1, y1), (x2, y2)), ((x1, y2), (x2, y1)), ((x1, y2), (x2, y2))) { bez(a, b, stroke: line) }
  for (a, b) in (((x2, y1), (x3, y1)), ((x2, y2), (x3, y1)), ((x2, y2), (x3, y2))) { bez(a, b, stroke: 1.4pt + blue) }
  let tag(x, y, t) = place(dx: x - 13pt, dy: y - 6pt, box(width: 26pt, height: 12pt, fill: white, align(center + horizon, text(size: 9pt, fill: grey, t))))
  let m = (x1 + x2) / 2
  let n = (x2 + x3) / 2
  tag(m, y1, "0.6"); tag(m, y2, "1.0"); tag(m - 34pt, 59pt, "0.4"); tag(m - 34pt, 89pt, "0.4")
  tag(n, y1, "1.0"); tag(n, y2, "1.0"); tag(n, 74pt, "0.5")
  let dot(x, y, name, value, color) = {
    place(dx: x - 5pt, dy: y - 5pt, circle(radius: 5pt, fill: color))
    at(x - 60pt, y - 34pt, 120pt, text(size: 9pt, fill: grey, name))
    at(x - 60pt, y - 23pt, 120pt, text(size: 14pt, weight: "bold", fill: color, value))
  }
  dot(x1, y1, "Midterm", "90", ink); dot(x1, y2, "Project", "80", ink)
  dot(x2, y1, "Learning outcome 1", "86.0", ink); dot(x2, y2, "Learning outcome 2", "82.9", ink)
  dot(x3, y1, "Program outcome 1", "85.0", blue); dot(x3, y2, "Program outcome 2", "82.9", blue)
  at(x1 - 60pt, 124pt, 120pt, text(size: 9pt, weight: "bold")[Grades])
  at(x2 - 60pt, 124pt, 120pt, text(size: 9pt, weight: "bold")[Course])
  at(x3 - 60pt, 124pt, 120pt, text(size: 9pt, weight: "bold", fill: blue)[Department])
})

// Issues per story point value.
#let points(rows, width: 170pt, height: 78pt) = {
  let slot = width / rows.len()
  let top = calc.max(..rows.map(r => r.at(1)))
  let base = height + 14pt
  box(width: width, height: height + 30pt, {
    for (i, (name, n)) in rows.enumerate() {
      let h = n / top * height
      bar(i * slot + slot / 2 - 9pt, base, 18pt, h)
      at(i * slot, base - h - 12pt, slot, text(size: 9pt, weight: "bold", str(n)))
      at(i * slot, base + 5pt, slot, text(size: 9pt, fill: grey, name))
    }
    place(dy: base, line(length: width, stroke: 0.6pt + ink))
  })
}

// Planned and done points per sprint.
#let velocity(rows, width: 282pt, height: 78pt) = {
  let slot = width / rows.len()
  let top = calc.max(..rows.map(r => calc.max(r.at(0), r.at(1))))
  let base = height + 14pt
  box(width: width, height: height + 30pt, {
    for (i, (planned, done)) in rows.enumerate() {
      let (hp, hd) = (planned / top * height, done / top * height)
      let x = i * slot + slot / 2
      bar(x - 14pt, base, 13pt, hp, fill: pale)
      bar(x + 0.5pt, base, 13pt, hd)
      at(x - 17.5pt, base - hp - 12pt, 20pt, text(size: 9pt, fill: grey, str(planned)))
      at(x - 2pt, base - hd - 12pt, 20pt, text(size: 9pt, weight: "bold", fill: blue, str(done)))
      at(i * slot, base + 5pt, slot, text(size: 9pt, fill: grey, "S" + str(i + 1)))
    }
    place(dy: base, line(length: width, stroke: 0.6pt + ink))
  })
}

// Commits per week of one member; all four on the same scale.
#let member(name, login, width: 228pt, height: 84pt, top: 18) = {
  let weeks = stats.contributors.at(login)
  let slot = width / weeks.len()
  let sum(k) = weeks.map(w => w.at(k)).sum()
  let base = height * calc.max(..weeks.map(w => w.at(0))) / top + 15pt
  box(width: width, {
    text(size: 10.4pt, weight: "bold", name)
    linebreak()
    text(size: 9pt, fill: grey)[#text(fill: blue, weight: "bold")[#sum(0) commits], #thousands(sum(1)) lines added, #thousands(sum(2)) removed]
    v(-3pt)
    box(width: width, height: base + 15pt, {
      for (i, w) in weeks.enumerate() {
        let h = w.at(0) / top * height
        bar(i * slot + 3pt, base, slot - 6pt, h)
        if w.at(0) > 0 { at(i * slot, base - h - 11.5pt, slot, text(size: 9pt, str(w.at(0)))) }
      }
      place(dy: base, line(length: width, stroke: 0.6pt + ink))
      for i in (0, 3, 7, 11) { at(calc.min(calc.max(i * slot + slot / 2 - 20pt, 0pt), width - 40pt), base + 5pt, 40pt, a: if i == 0 { left } else if i == 11 { right } else { center }, text(size: 9pt, fill: grey, day(stats.weeks.at(i)))) }
    })
  })
}

// Lines added and removed per week, whole repository.
#let frequency(up: 150pt) = {
  let slot = W / stats.weeks.len()
  let top = calc.max(..stats.code_frequency.map(w => w.at(0)))
  let base = up + 13pt
  box(width: W, height: up + 50pt, {
    for (i, (a, d)) in stats.code_frequency.enumerate() {
      let (ha, hd) = (a / top * up, d / top * up)
      bar(i * slot + 7pt, base, slot - 14pt, ha)
      if a > 0 {
        at(i * slot, base - ha - 11.5pt, slot, text(size: 9pt, weight: "bold", fill: blue, thousands(a)))
        place(dx: i * slot + 7pt, dy: base, rect(width: slot - 14pt, height: hd, fill: pale))
        at(i * slot, base + hd + 3pt, slot, text(size: 9pt, fill: grey, thousands(d)))
      }
      at(i * slot, base + 26pt, slot, text(size: 9pt, fill: grey, day(stats.weeks.at(i))))
    }
    place(dy: base, line(length: W, stroke: 0.6pt + ink))
  })
}

// GitHub Flow: main, two short branches, sprint tags, and what main turns into.
#let branches() = box(width: W, height: 112pt, {
  let y = 66pt
  let b = 24pt
  let branch(x0, x1, name) = {
    place(curve(stroke: 1.6pt + grey, curve.move((x0, y)), curve.cubic((x0 + 18pt, y), (x0 + 14pt, b), (x0 + 34pt, b)), curve.line((x1 - 34pt, b)), curve.cubic((x1 - 14pt, b), (x1 - 18pt, y), (x1, y))))
    for t in (0.3, 0.5, 0.7) { let x = x0 + (x1 - x0) * t; place(dx: x - 3.5pt, dy: b - 3.5pt, circle(radius: 3.5pt, fill: white, stroke: 1.4pt + grey)) }
    at(x0, b - 21pt, x1 - x0, text(size: 9pt, raw(name)))
    at(x0, b + 9pt, x1 - x0, text(size: 9pt, fill: grey)[review and green CI])
  }
  place(dy: y, line(start: (36pt, 0pt), length: W - 36pt, stroke: 2.2pt + blue))
  label(0pt, y - 6pt, "main", fill: blue, weight: "bold", size: 10.4pt)
  branch(62pt, 232pt, "feat/49-tr-en-interface")
  branch(262pt, 432pt, "fix/106-grade-import-errors")
  for x in (62pt, 232pt, 262pt, 432pt) { place(dx: x - 4pt, dy: y - 4pt, circle(radius: 4pt, fill: blue)) }
  let below(x, t, s) = { route((x, y + 4pt), (x, y + 18pt)); at(calc.min(x - 80pt, W - 130pt), y + 20pt, 160pt, text(size: 9pt)[#text(weight: "bold", t) \ #text(fill: grey, s)]) }
  below(232pt, "squash merge", "one commit, one image, live")
  below(432pt, [tag `sprint-5`], "end of the sprint")
})

// From a pull request to the running site.
#let pipeline() = box(width: W, height: 130pt, {
  let h = 54pt
  let y = 0pt
  let w = 104pt
  let g = (W - 4 * w) / 3
  let x = range(4).map(i => i * (w + g))
  for i in range(3) { route(color: ink, arrow: true, (x.at(i) + w, h / 2), (x.at(i + 1), h / 2)) }
  part(x.at(0), y, w, h, "PR and main", "CI", [three jobs, \ median 106 s])
  part(x.at(1), y, w, h, "Teammate", "Review, merge", [one approval, \ squash to `main`])
  part(x.at(2), y, w, h, "Green main", "Docker image", [in GitHub's registry, \ named by commit])
  part(x.at(3), y, w, h, "Render", "Live", [`/healthz/` answers \ with that commit], color: blue)
  let y2 = 76pt
  part(x.at(0), y2, x.at(1) + w - x.at(0), h, "The three jobs of CI", "test, e2e, report", [lint, migrations, unit tests and coverage; \ browser and accessibility tests; these two PDFs])
  part(x.at(2), y2, x.at(3) + w - x.at(2), h, "Every night at 03:00", "Backup", [dump, encrypt, restore into an empty \ database, compare every table])
  route((x.at(0) + w / 2, h), (x.at(0) + w / 2, y2))
  route(color: ink, arrow: true, (x.at(3) + w / 2, h), (x.at(3) + w / 2, y2))
})
