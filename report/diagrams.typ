// Figures of the CSE 321 report, drawn here so their text stays readable on A4.
// Check against docs/er.d2 (manage.py er_diagram) and docs/classes.d2 (manage.py class_diagram).
#import "template.typ": *
#let rowh = 11.4pt
#let headh = 14pt
#let node(x, y, w, title, rows, fact: false) = place(dx: x, dy: y, box(width: w, stroke: if fact { 1.5pt + blue } else { 0.8pt + ink }, fill: white, inset: 0.4pt, {
  set text(size: 9pt)
  set par(leading: 0.3em, spacing: 0pt)
  block(width: 100%, height: headh, fill: if fact { tint } else { zebra }, inset: (x: 5pt), spacing: 0pt, align(horizon, text(weight: "bold", fill: if fact { blue } else { ink }, title)))
  for r in rows { block(width: 100%, height: rowh, inset: (x: 5pt), spacing: 0pt, align(horizon, r)) }
  v(2pt)
}))
#let tall(n) = headh + n * rowh + 2pt
#let mid(y, r) = y + headh + (r - 0.5) * rowh // centre of row r
#let pk(t) = text(weight: "bold", t)
#let fk(t) = text(fill: blue, box[→#h(1.5pt)#t])
#let bw = 105pt
#let X = (0pt, 125.6pt, 251.3pt, 377pt)
#let R = X.map(x => x + bw)

// --- tables and keys ---
#let er() = {
  let (a, b, c) = (0pt, 100pt, 226pt)
  let H = c + tall(6)
  box(width: W, height: H, {
    let m = 52.5pt
    let one(x, y) = label(x, y, [1], fill: blue, weight: "bold")
    let many(x, y) = label(x, y, [\*], fill: blue, weight: "bold", size: 12pt)
    for i in (0, 1, 2) { one(R.at(i) + 3pt, mid(a, 2) - 11pt); many(X.at(i + 1) - 7pt, mid(a, 2) - 10pt) }
    many(X.at(1) - 6pt, mid(a, 3) - 1pt); one(R.at(0) + 2.5pt, mid(b, 1) + 1pt)
    many(X.at(3) + m + 3pt, a + tall(4) + 2pt); one(X.at(3) + m + 3pt, b - 12pt)
    many(X.at(3) + m + 3pt, b + tall(4) + 2pt); one(X.at(3) + m + 3pt, c - 12pt)
    for (i, k) in ((1, 5), (2, 4)) { one(X.at(i) + m + 3pt, a + tall(k) + 2pt); many(X.at(i) + m + 3pt, b - 9pt) }
    one(X.at(0) + m + 3pt, b + tall(3) + 2pt); many(X.at(0) + m + 3pt, c - 9pt)
    one(R.at(1) + 2.5pt, mid(b, 2) + 1pt); many(X.at(2) - 6pt, mid(b, 2) + 1pt)
    many(R.at(0) + 2pt, mid(c, 3) + 1pt); one(X.at(1) - 6pt, mid(b, 6) - 11pt)
    many(R.at(0) + 2pt, mid(c, 2) - 9pt); one(X.at(1) - 6pt, mid(c, 2) - 11pt)
    one(R.at(1) + 2.5pt, mid(a, 4) - 11pt); many(R.at(1) + 2.5pt, mid(c, 2) - 9pt)
    many(R.at(1) + 2.5pt, mid(c, 3) + 1pt); one(X.at(2) - 6pt, mid(c, 3) + 1pt)
    many(R.at(1) + 2.5pt, mid(a, 5) + 1pt); many(X.at(2) - 6pt, mid(c, 1) - 10pt)
    route((X.at(1), mid(a, 2)), (R.at(0), mid(a, 2)))
    route((X.at(1), mid(a, 3)), (R.at(0) + 11pt, mid(a, 3)), (R.at(0) + 11pt, mid(b, 1)), (R.at(0), mid(b, 1)))
    route((X.at(2), mid(a, 2)), (R.at(1), mid(a, 2)))
    route((X.at(3), mid(a, 2)), (R.at(2), mid(a, 2)))
    route((X.at(3) + m, a), (X.at(3) + m, b))
    route((X.at(3) + m, b), (X.at(3) + m, c))
    route((X.at(1) + m, b), (X.at(1) + m, a))
    route((X.at(2), mid(b, 2)), (R.at(1), mid(b, 2)))
    route((X.at(2) + m, b), (X.at(2) + m, a))
    route((X.at(0) + m, c), (X.at(0) + m, b))
    route((R.at(0), mid(c, 3)), (R.at(0) + 7pt, mid(c, 3)), (R.at(0) + 7pt, mid(b, 6)), (X.at(1), mid(b, 6)))
    route((R.at(0), mid(c, 2)), (X.at(1), mid(c, 2)))
    route((R.at(1), mid(c, 2)), (R.at(1) + 9pt, mid(c, 2)), (R.at(1) + 9pt, mid(a, 4)), (R.at(1), mid(a, 4)))
    route((R.at(1), mid(c, 3)), (X.at(2), mid(c, 3)))
    route(dash: "dashed", (X.at(2), mid(c, 1)), (R.at(1) + 13.5pt, mid(c, 1)), (R.at(1) + 13.5pt, mid(a, 5)), (R.at(1), mid(a, 5)))
    node(X.at(0), a, bw, "course", (pk[id], [code, unique], [name], [ects], [is_elective], [threshold]))
    node(X.at(1), a, bw, "courseoffering", (pk[id], fk[course_id], fk[term_id], [ects], [syllabus_text, beside]))
    node(X.at(2), a, bw, "learningoutcome", (pk[id], fk[offering_id], [code], [description]))
    node(X.at(3), a, bw, "lopoweight", (pk[id], fk[learning_outcome_id], fk[component_id], [weight, 1 to 5]))
    node(X.at(0), b, bw, "term", (pk[id], [year], [season]))
    node(X.at(1), b, bw, "assessment", (pk[id], fk[offering_id], fk[replaces_id], [name], [max_score], [percent, held_on], [questions]))
    node(X.at(2), b, bw, "assessmentloweight", (pk[id], fk[assessment_id], fk[learning_outcome_id], [weight, 0 to 1]))
    node(X.at(3), b, bw, "pocomponent", (pk[id], fk[program_outcome_id], [code], [description]))
    node(X.at(0), c, bw, "grade", (pk[id, term_id], fk[enrollment_id], fk[assessment_id], fk[term_id], [status], [score]), fact: true)
    node(X.at(1), c, bw, "enrollment", (pk[id], fk[offering_id], fk[student_id]))
    node(X.at(2), c, bw, "auth_user", (pk[id], [username, unique], [email], [and 8 more]))
    node(X.at(3), c, bw, "programoutcome", (pk[id], [code, unique], [description]))
  })
}
// The tables around the core; each foreign key is named after the table it points to.
#let er-rest() = {
  let (a, b, c) = (0pt, 126pt, 196pt)
  box(width: W, height: c - 1pt + tall(4), {
    node(X.at(0), a, bw, "scansheet", (text[#pk[id], #fk[session_id]], [student_number], [name, absent], [scores, confidence], [written_total, crops], [edited, updated_at]))
    node(X.at(1), a, bw, "scansession", (pk[id], fk[assessment_id], fk[created_by_id], [token, unique], [covers, parts], [question_max], [created_at]))
    node(X.at(2), a, bw, "questionscore", (pk[id], fk[enrollment_id], fk[assessment_id], fk[learning_outcome_id], [score], [grade_score]))
    node(X.at(3), a, bw, "planitem", (pk[id], fk[offering_id], fk[source_id], [kind, week], [date, given_on], [title, title_tr]))
    node(X.at(0), a + tall(6) + 3.5pt, bw, "seenscores", (text[#pk[id], #fk[student_id]], [scores, seen_at]))
    node(X.at(1), b - 22pt, bw, "gradechange", (pk[id], [grade_id, action], [changed_at], [changed_by], [before, after]))
    node(X.at(2), b - 33pt, bw, "coursefile", (pk[id], fk[offering_id], fk[uploaded_by_id], [kind, name], [content_type, size], [data, found], [created_at]))
    node(X.at(3), b - 33pt, bw, "poaction", (pk[id], fk[program_outcome_id], fk[updated_by_id], [text], [score_then], [updated_at]))
    node(X.at(0), a + tall(6) + tall(2) + 7pt, bw, "coursesyllabus", (text[#pk[id], #fk[course_id]], [data, read_at]))
    node(X.at(0), a + tall(6) + 2 * tall(2) + 10.5pt, bw, "graduatingstudent", (text[#pk[id], #fk[student_id], year],))
    node(X.at(0), a + tall(6) + 2 * tall(2) + tall(1) + 14pt, bw, "departmenttarget", (text[#pk[id], #fk[changed_by_id]], [value, reason], [changed_at]))
    node(X.at(1), c - 11pt, bw, "markreminder", (pk[id], fk[assessment_id], fk[sent_by_id], [sent_at]))
    node(X.at(2), c + 35pt, 232pt, "headrequest", (text[#pk[id], #fk[to_id], #fk[sent_by_id], text, sent_at, done_at],))
    node(X.at(2), c, 232pt, "courseoffering_instructors", (text[#pk[id], #fk[courseoffering_id], #fk[user_id]],))
  })
}
#let er-scores() = {
  let w = (106pt, 129pt, 118pt, 113pt)
  let g = (W - w.sum()) / 3
  let x = range(4).map(i => w.slice(0, i).sum(default: 0pt) + i * g)
  box(width: W, height: tall(5), {
    node(x.at(0), 0pt, w.at(0), "student_lo_scores", (pk[offering_id], pk[student_id], pk[learning_outcome_id], [score]), fact: true)
    node(x.at(1), 0pt, w.at(1), "student_component_scores", (pk[offering_id], pk[student_id], pk[component_id], [program_outcome_id], [score]), fact: true)
    node(x.at(2), 0pt, w.at(2), "cross_course_po_scores", (pk[student_id], pk[program_outcome_id], [score]), fact: true)
    node(x.at(3), 0pt, w.at(3), "department_po_means", (pk[program_outcome_id], [score], [students]), fact: true)
  })
}

// --- classes ---
#let classes() = {
  let (a, b, c) = (0pt, 86pt, 194pt)
  let m = 52.5pt
  let one(x, y) = label(x, y, [1], fill: blue, weight: "bold")
  let many(x, y) = label(x, y, [\*], fill: blue, weight: "bold", size: 12pt)
  box(width: W, height: c + tall(4), {
    let h(y, r, l, i) = { // many on the right (class i + 1), one on the left
      route((X.at(i + 1), mid(y, r)), (R.at(i), mid(y, r)))
      one(R.at(i) + 3pt, mid(y, r) - 11pt); many(X.at(i + 1) - 7pt, mid(y, r) - 10pt)
    }
    let v(i, from, to, fromh) = { // many above, one below
      route((X.at(i) + m, from + fromh), (X.at(i) + m, to))
      many(X.at(i) + m + 3pt, from + fromh + 2pt); one(X.at(i) + m + 3pt, to - 12pt)
    }
    h(a, 1, 1, 0); h(a, 1, 1, 1); h(a, 1, 1, 2)
    route((X.at(1), mid(a, 3)), (R.at(0) + 11pt, mid(a, 3)), (R.at(0) + 11pt, mid(b, 1)), (R.at(0), mid(b, 1)))
    many(X.at(1) - 6pt, mid(a, 3) - 1pt); one(R.at(0) + 2pt, mid(b, 1) + 1pt)
    v(3, a, b, tall(1)); v(3, b, c, tall(2))
    let up(i, from, to, toh) = { route((X.at(i) + m, from), (X.at(i) + m, to + toh)); one(X.at(i) + m + 3pt, to + toh + 2pt); many(X.at(i) + m + 3pt, from - 9pt) }
    up(1, b, a, tall(4)); up(2, b, a, tall(2)); up(0, c, b, tall(2))
    route((X.at(2), mid(b, 2)), (R.at(1), mid(b, 2)))
    one(R.at(1) + 2.5pt, mid(b, 2) + 1pt); many(X.at(2) - 6pt, mid(b, 2) + 1pt)
    route((R.at(0), mid(c, 3)), (R.at(0) + 8pt, mid(c, 3)), (R.at(0) + 8pt, mid(b, 4)), (X.at(1), mid(b, 4)))
    many(R.at(0) + 2pt, mid(c, 3) + 1pt); one(X.at(1) - 6pt, mid(b, 4) - 11pt)
    route((R.at(0), mid(c, 1)), (X.at(1), mid(c, 1)))
    many(R.at(0) + 2pt, mid(c, 1) - 9pt); one(X.at(1) - 6pt, mid(c, 1) - 11pt)
    route((R.at(1), mid(c, 1)), (R.at(1) + 9pt, mid(c, 1)), (R.at(1) + 9pt, mid(a, 3)), (R.at(1), mid(a, 3)))
    one(R.at(1) + 2.5pt, mid(a, 3) - 11pt); many(R.at(1) + 2.5pt, mid(c, 1) - 9pt)
    route((R.at(1), mid(c, 2)), (X.at(2), mid(c, 2)))
    many(R.at(1) + 2.5pt, mid(c, 2) + 1pt); one(X.at(2) - 6pt, mid(c, 2) + 1pt)
    route(dash: "dashed", (X.at(2), mid(c, 1)), (R.at(1) + 13.5pt, mid(c, 1)), (R.at(1) + 13.5pt, mid(a, 4)), (R.at(1), mid(a, 4)))
    many(R.at(1) + 2.5pt, mid(a, 4) + 1pt); many(X.at(2) - 6pt, mid(c, 1) - 10pt)
    node(X.at(0), a, bw, "Course", ([code, name: str], [ects: int], [is_elective: bool], [threshold: int]))
    node(X.at(1), a, bw, "CourseOffering", ([ects: int], [syllabus_text, beside], [clean()], [save()]), fact: true)
    node(X.at(2), a, bw, "LearningOutcome", ([code: str], [description: text]))
    node(X.at(3), a, bw, "LOPOWeight", ([weight: 1 to 5],))
    node(X.at(0), b, bw, "Term", ([year: int], [season: choice]))
    node(X.at(1), b, bw, "Assessment", ([name: str], [max_score, percent], [held_on: date], [questions: JSON], [term_grades()], [clean()]))
    node(X.at(2), b, bw, "AssessmentLOWeight", ([weight: 0 to 1], [clean()]))
    node(X.at(3), b, bw, "POComponent", ([code: str], [description: text]))
    node(X.at(0), c, bw, "Grade", ([status: choice], [score: Decimal], [clean()], [save()]), fact: true)
    node(X.at(1), c, bw, "Enrollment", ([clean()], [ ]))
    node(X.at(2), c, bw, "User", ([username, email], [groups: the role]))
    node(X.at(3), c, bw, "ProgramOutcome", ([code: str], [description: text]))
  })
}

// --- what runs ---
#let architecture() = {
  let (l, c, r) = (0pt, 166pt, 346pt)
  let (lw, cw, rw) = (122pt, 150pt, 136pt)
  box(width: W, height: 296pt, {
    let cx = c + cw / 2
    route(color: ink, arrow: true, (cx, 46pt), (cx, 78pt))
    label(cx + 6pt, 56pt, [HTTPS])
    route(color: blue, width: 1.3pt, arrow: true, (cx - 22pt, 172pt), (cx - 22pt, 214pt))
    route(color: blue, width: 1.3pt, arrow: true, (cx + 22pt, 214pt), (cx + 22pt, 172pt))
    at(cx - 82pt, 187pt, 56pt, a: right, text(size: 9pt, fill: blue)[grades in])
    label(cx + 27pt, 187pt, [scores out], fill: blue)
    route(color: ink, arrow: true, (l + lw / 2, 58pt), (l + lw / 2, 102pt))
    label(l + lw / 2 + 5pt, 74pt, [green `main`])
    route(color: ink, arrow: true, (l + lw, 130pt), (c, 130pt))
    label(l + lw + 4pt, 117pt, [deploy])
    route(color: ink, arrow: true, (c, 254pt), (l + lw, 254pt))
    label(l + lw + 8pt, 241pt, [dump])
    let rx = c + cw
    for y in (25pt, 96pt, 167pt, 255pt) { route(color: ink, arrow: true, (rx, 125pt), (rx + 15pt, 125pt), (rx + 15pt, y), (r, y)) }
    part(c, 0pt, cw, 46pt, "Browser", "Computer or phone", [three roles, two languages])
    part(c, 78pt, cw, 94pt, "Web app", "Django 5.2, gunicorn", [roles and pages \ grade entry and scoring \ read only API \ undo files in a temp folder], color: blue)
    part(c, 214pt, cw, 82pt, "Database", "PostgreSQL 16", [normalized tables \ grades: a partition per term \ score tables, one mat. view], color: blue)
    part(l, 0pt, lw, 58pt, "GitHub Actions", "CI", [lint, tests, \ browser tests])
    part(l, 102pt, lw, 58pt, "GitHub registry", "Docker image", [named after \ its commit])
    part(l, 214pt, lw, 82pt, "GitHub Actions", "Nightly backup", [encrypted, 30 days \ restore test \ score table check])
    part(r, 0pt, rw, 50pt, "Third party", "Bologna catalogue", [outcomes, levels, ECTS])
    part(r, 65pt, rw, 62pt, "Third party", "LLM API", [reads papers and \ syllabuses, answers], dash: "dashed")
    part(r, 142pt, rw, 50pt, "Third party", "ALMS (Moodle)", [gradebook], dash: "dashed")
    part(r, 214pt, rw, 82pt, "Notifications", "E-mail", [Brevo over HTTPS, \ or SMTP], dash: "dashed")
  })
}

// --- before and after, each pair on its own scale ---
#let gains(rows) = box(width: W, height: rows.len() * 40pt, {
  let (x0, full) = (172pt, 226pt)
  for (i, (name, what, before, after, bt, at-, ratio)) in rows.enumerate() {
    let y = i * 40pt
    place(dx: 0pt, dy: y + 1pt, box(width: 164pt, { set par(leading: 0.4em); text(size: 9.4pt)[*#name* \ #text(size: 9pt, fill: grey, what)] }))
    place(dx: x0, dy: y, rect(width: full, height: 11pt, fill: pale, radius: (right: 1.5pt)))
    place(dx: x0, dy: y + 13pt, rect(width: calc.max(after / before * full, 1.5pt), height: 11pt, fill: blue, radius: (right: 1.5pt)))
    label(x0 + 5pt, y + 2pt, bt, fill: ink)
    label(x0 + calc.max(after / before * full, 1.5pt) + 5pt, y + 15pt, at-, fill: blue, weight: "bold")
    at(x0 + full + 14pt, y + 4pt, W - x0 - full - 14pt, a: right, text(size: 13pt, weight: "bold", fill: blue, ratio))
  }
})
