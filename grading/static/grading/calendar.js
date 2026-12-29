// The month calendar with its assistant. It draws what board.py says and draws it again after
// every change. The assistant proposes changes as buttons; nothing changes before a click.
"use strict";
(() => {
  const page = document.querySelector(".planner");
  if (!page) return;
  let board = JSON.parse(document.getElementById("board-data").textContent);
  const words = JSON.parse(document.getElementById("board-words").textContent), $ = (s) => document.querySelector(s);
  const month = $(".month"), tip = $(".day-tip"), bubble = $(".planner .bubble"), next = $(".talk-next"), form = $(".skills-ask"), field = form.elements.question, picker = $("#course-file"), canvas = $(".planner canvas"), list = $(".course-list");
  const lang = document.documentElement.lang, calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const safe = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const fill = (key, values = {}) => safe(words[key]).replace(/\{(\w+)\}/g, (_, name) => safe(values[name]));
  // Days are plain dates: noon keeps them on their day in every time zone.
  const day = (iso) => new Date(`${iso}T12:00:00`), iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const plus = (d, n) => { const other = new Date(d); other.setDate(d.getDate() + n); return other; }, between = (a, b) => Math.round((b - a) / 864e5);
  const say = (d, options) => new Intl.DateTimeFormat(lang, options).format(d), full = (d) => say(d, { day: "numeric", month: "long", weekday: "long" });
  const one = new Intl.NumberFormat(lang, { maximumFractionDigits: 1 });
  const today = day(board.today), start = day(board.start), course = (id) => board.courses.find((c) => c.id === id), mine = () => board.courses.filter((c) => c.own);  // the head also sees the days of the others
  const week = (d) => Math.floor(between(start, d) / 7) + 1;
  const away = (d) => { const n = between(today, d); return n === 0 ? fill("today") : n === 1 ? fill("tomorrow") : n === -1 ? fill("yesterday") : fill(n > 0 ? "ahead" : "ago", { n: Math.abs(n) }); };
  const ORDER = { exam: 0, project: 1, homework: 2, lecture: 3 };
  let shown = new Date(today.getFullYear(), today.getMonth(), 1, 12), chosen = "", ghosts = null, lit = null, history = window.ada.memory(), turn = 0, wanted = null, dragged = null, carried = null;

  // The head sees every course, or only the ones they teach; the choice stays.
  const mineKey = $(".whose");
  let onlyMine = false;
  try { onlyMine = Boolean(mineKey) && localStorage.getItem("aculator-only-mine") === "1"; } catch { /* private window */ }
  const nameMine = () => { if (!mineKey) return; mineKey.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String((b.dataset.mine === "1") === onlyMine))); window.slider(mineKey); };
  nameMine();

  // On a day with an exam or a hand-in of the same course, its lecture line says nothing new.
  function on(date) {
    const all = board.items.filter((i) => i.date === date && (!onlyMine || course(i.course)?.own)).sort((a, b) => ORDER[a.kind] - ORDER[b.kind]);
    return all.filter((i) => i.kind !== "lecture" || !all.some((o) => o.course === i.course && (o.kind === "exam" || o.kind === "project" || o.title === i.title) && o !== i));
  }
  const short = (i) => `${safe(course(i.course)?.short || "")} ${i.kind === "exam" ? fill("exam_short") : i.kind === "project" ? fill("project_short") : safe(i.title.split(":")[0])}`;

  function drawMonth(direction = 0) {
    const first = plus(shown, -((shown.getDay() + 6) % 7)), days = new Date(shown.getFullYear(), shown.getMonth() + 1, 0).getDate(), rows = Math.ceil(((shown.getDay() + 6) % 7 + days) / 7);
    $("#month-name").textContent = say(shown, { month: "long" }).replace(/^./, (c) => c.toLocaleUpperCase(lang));
    $('[data-turn="0"]').hidden = shown.getMonth() === today.getMonth() && shown.getFullYear() === today.getFullYear();
    let html = `<span class="dn wk">${fill("week")}</span>${[0, 1, 2, 3, 4, 5, 6].map((i) => `<span class="dn">${safe(say(plus(first, i), { weekday: "short" }))}</span>`).join("")}`;
    for (let r = 0; r < rows; r += 1) {
      const monday = plus(first, r * 7), n = week(monday), inside = n >= 1 && n <= board.weeks;
      html += inside ? `<button type="button" class="wk${n === week(today) ? " now" : ""}" data-week="${n}" aria-label="${fill("week_n", { n })}">${n}</button>` : '<span class="wk"></span>';
      for (let c = 0; c < 7; c += 1) {
        const d = plus(monday, c), key = iso(d), items = on(key), due = items.filter((i) => i.kind !== "lecture"), taught = items.filter((i) => i.kind === "lecture"), maybe = ghosts ? ghosts.days.filter((g, i) => g.date === key && ghosts.on.has(i)) : [];
        const classes = ["day", d.getMonth() !== shown.getMonth() && "off", d < today && key !== board.today && "past", key === board.today && "today", items.length && "has", maybe.length && "maybe", lit && (items.some((i) => i.course === lit) ? "lit" : "dim")].filter(Boolean).join(" ");
        html += `<button type="button" class="${classes}" data-day="${key}" tabindex="${key === (chosen || board.today) ? 0 : -1}" aria-pressed="${key === chosen}"><span class="sr-only">${safe(full(d))}${items.length ? `, ${items.map((i) => `${safe(course(i.course)?.code || "")} ${safe(i.title)}`).join(", ")}` : ""}</span><b aria-hidden="true">${d.getDate()}</b>${due.slice(0, 3).map((i) => `<span aria-hidden="true" class="e ${i.kind}"${board.teaches && course(i.course)?.own ? ` draggable="true" data-item="${i.id}"` : ""}>${short(i)}</span>`).join("")}${due.length > 3 ? `<span aria-hidden="true" class="e more">+${due.length - 3}</span>` : ""}${maybe.slice(0, 2).map((g) => `<span aria-hidden="true" class="e ghost">${safe(g.title_tr && lang.startsWith("tr") ? g.title_tr : g.title)}</span>`).join("")}${!maybe.length && taught.length ? `<span aria-hidden="true" class="e lecture">${taught.map((i) => safe(course(i.course)?.short || "")).join(" ")}</span>` : ""}</button>`;
      }
    }
    month.innerHTML = html;
    if (!month.querySelector('.day[tabindex="0"]')) month.querySelector(".day:not(.off)").tabIndex = 0;
    if (direction && !calm) month.animate([{ opacity: 0, transform: `translateX(${direction * 28}px)` }, { opacity: 1, transform: "none" }], { duration: 260, easing: "cubic-bezier(.2,.8,.2,1)" });
  }

  const icon = (name) => `<svg class="icon" aria-hidden="true"><use href="${safe(page.dataset.icons)}#${name}"/></svg>`;
  // The pencil on a file: its name, what it is, or a newer file in its place.
  function editFile(id) {
    const file = board.courses.flatMap((c) => c.files).find((f) => f.id === id), row = list.querySelector(`[data-edit-file="${id}"]`)?.closest("li");
    if (!row) return;
    const stem = file.name.replace(/\.[^.]+$/, "");
    row.innerHTML = `<form class="file-edit"><input name="name" maxlength="140" required aria-label="${fill("file_name")}" value="${safe(stem)}"><select name="kind" aria-label="${fill("kind")}">${Object.entries(words.kinds).map(([k, label]) => `<option value="${k}"${k === file.kind ? " selected" : ""}>${safe(label)}</option>`).join("")}</select><label class="action newer">${fill("newer_file")}<input type="file" name="file" class="sr-only"></label><button class="action" type="submit">${fill("save")}</button><button class="action quiet" type="button" data-cancel-file>${fill("back")}</button></form>`;
    const edit = row.querySelector("form"), input = edit.elements.name;
    input.focus(); input.select();
    edit.elements.file.addEventListener("change", () => { const f = edit.elements.file.files[0]; if (f) { edit.querySelector(".newer").firstChild.textContent = f.name; if (input.value === stem) input.value = f.name.replace(/\.[^.]+$/, ""); } });
    edit.addEventListener("keydown", (event) => { if (event.key === "Escape") drawCourses(); });
    edit.addEventListener("submit", async (event) => {
      event.preventDefault();
      const body = new FormData(edit);
      if (!edit.elements.file.files[0]) body.delete("file");
      const answer = await post(`/files/${id}/edit/`, body);
      if (answer.problem) { trouble(answer.problem); page.scrollIntoView({ block: "start" }); return; }
      type(words.done, "good");
      list.querySelector(`[data-edit-file="${id}"]`)?.focus();
    });
  }
  const round = (name) => `<span class="key" aria-hidden="true">${icon(name)}</span>`, link = (url, name, key) => `<a class="key-link" href="${safe(url)}">${round(name)}${fill(key)}</a>`;
  function drawCourses() {
    list.closest("section").hidden = !mine().length && !document.getElementById("syllabuses");
    list.innerHTML = mine().map((c) => {
      const files = c.files.length ? `<ul class="files">${c.files.map((f) => `<li><a href="${safe(f.url)}" target="_blank" rel="noopener">${safe(f.name)}</a> <span class="muted">${safe(words.kinds[f.kind])}</span>${board.teaches ? `${f.kind === "syllabus" && "claude" in page.dataset && !board.items.some((i) => i.course === c.id) ? ` <button type="button" class="action" data-read="${f.id}">${fill("read")}</button>` : ""} <span class="file-keys"><button type="button" class="gicon" data-edit-file="${f.id}" title="${fill("edit")}" aria-label="${fill("edit")}: ${safe(f.name)}">${icon("edit")}</button><button type="button" class="gicon" data-drop-file="${f.id}" title="${fill("delete")}" aria-label="${fill("delete")}: ${safe(f.name)}">${icon("bin")}</button></span>` : ""}</li>`).join("")}</ul>` : board.teaches ? `<p class="muted">${fill("no_files")}</p>` : "";
      const head = `<div class="course-head"><h3><span>${safe(c.code)}</span> ${safe(c.name)}</h3>${c.mean == null ? "" : `<p class="mean">${one.format(c.mean)}</p>`}</div>`;
      if (!board.teaches) return `<section class="card" id="course-${c.id}" data-course="${c.id}" data-code="${safe(c.code)}" data-name="${safe(c.name)}" data-state="${c.mean == null ? "" : one.format(c.mean)}">${head}<p class="course-links">${link(c.syllabus, "book", "syllabus")}</p><p class="marks">${c.marks.length ? c.marks.map((m) => `<span>${safe(m.name)} <b>${one.format(m.value)}</b></span>`).join("") : fill("no_marks")}</p>${files}</section>`;
      const table = c.students.length ? `<details class="class"><summary>${fill("class", { n: c.students.length })}</summary><div class="table-wrap" tabindex="0" role="region" aria-label="${safe(c.code)}"><table><thead><tr><th scope="col">${fill("student")}</th>${c.graded.map((g) => `<th scope="col">${safe(g)}</th>`).join("")}<th scope="col">${fill("mean")}</th></tr></thead><tbody>${c.students.map((s) => `<tr><th scope="row"><a href="${safe(s.url)}">${safe(s.name)}</a></th>${s.marks.map((m) => `<td>${m == null ? `<span class="missing"><span class="sr-only">${fill("none")}</span></span>` : one.format(m)}</td>`).join("")}<td><b>${s.mean == null ? "" : one.format(s.mean)}</b></td></tr>`).join("")}</tbody></table></div></details>` : "";
      return `<section class="card" id="course-${c.id}" data-course="${c.id}" data-code="${safe(c.code)}" data-name="${safe(c.name)}" data-state="${c.mean == null ? "" : one.format(c.mean)}">${head}<p class="course-links"><button type="button" class="key-link" data-pick="${c.id}">${round("plus")}${fill("upload")}</button>${link(c.syllabus, "book", "syllabus")}<button type="button" class="key-link" data-class="${c.id}">${round("student")}${fill("class_list")}</button>${link(c.report, "target", "report")}${link(c.book, "sheet", "excel")}</p>${files}${table}</section>`;
    }).join("");
    window.shelf(list);
  }

  // The calculator and its bubble.
  // Its display says words, never a bare number: "WEEK 15", "29 DECEMBER".
  let display = ["", "plain"];
  const put = (text, tone = "plain") => canvas.calculator?.words(text.toLocaleUpperCase(lang), tone);
  const type = (text, tone = "plain") => { display = [String(text), tone]; put(...display); };
  const dayName = (d) => say(d, { day: "numeric", month: "long" });
  canvas.addEventListener("ready", () => { put(...display); if (home) { act("invite"); takeTurns(); } }, { once: true });
  const act = (name) => canvas.calculator?.act(name);
  // A question may be pressed far below the bubble: keep the page as tall as it was and go up to Ada, who is thinking.
  const talk = $(".month-talk");
  const goToAda = (tall) => { talk.style.minHeight = `${tall}px`; if (talk.getBoundingClientRect().top < 0) talk.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" }); };
  function speak({ title = "", lines = [], html = "", buttons = "", show = "", tone, hints = false, asked = "", keep = false }) {
    turn += 1;
    talk.style.minHeight = "";
    if (!keep) asking = null;
    leaveHome();
    bubble.innerHTML = `${asked ? `<p class="sr-only">${fill("you")}: ${safe(asked)}</p>` : ""}${title ? `<h2>${title}</h2>` : ""}${lines.map((l) => `<p${title ? "" : ' class="answer"'}>${l}</p>`).join("")}${html}`;
    next.innerHTML = buttons;
    $(".skills-hints").innerHTML = hints ? window.hints(words.hints.map((h) => h.replace("{name}", board.about)), board.head ? ["clock", "target", "student"] : board.teaches ? ["clock", "person", "student"] : ["clock", "target", "book"]) : "";
    if (show !== "") type(show, tone);
    if (!calm) bubble.animate([{ transform: "scale(.985)", opacity: 0.55 }, { transform: "none", opacity: 1 }], { duration: 220, easing: "ease-out" });
  }
  const task = (t, i) => `<button type="button" class="task" ${t.do === "note" ? `data-note="${i}"` : t.do === "day" ? `data-go="${t.date}"` : t.do === "upload" ? `data-pick="${t.course}" data-kind="syllabus"` : t.do === "phone" ? `data-phone="${t.exam}" data-hand="${safe(t.url)}"` : `data-open="${safe(t.url)}"`}>${safe(t.text)}</button>`;
  // The first thing on the page is a person, not a number: hello by name, what waits, and an invitation to talk.
  let home = false, homeTimers = [], popped = 0, met = false;
  const later = (seconds, what) => homeTimers.push(setTimeout(what, seconds * 1000));
  function leaveHome() { home = false; homeTimers.forEach(clearTimeout); homeTimers = []; hidePop(); field.placeholder = field.dataset.calm; }
  function welcome(lead = "") {
    chosen = "";
    const n = week(today), title = lead || fill(met ? "what_else" : "title", { name: board.name }), first = !met && !lead;
    speak({ title, lines: [...(board.period ? [safe(board.period)] : []), ...fill(board.tasks.length === 1 ? "waits_one" : board.tasks.length ? "waits" : "calm", { week: n, n: board.tasks.length }).split("|")], html: board.tasks.length ? `<div class="tasks">${board.tasks.map(task).join("")}</div>` : "", show: words.hello.replace("{name}", board.name), hints: true });
    met = home = true;
    if (calm) return;
    if (canvas.calculator) { if (first) act("invite"); takeTurns(); }
    later(3, () => examples(0));
    later(7, pop);
  }
  // What the head asks for before a visit, in full; "Done" takes it off the page.
  function note(t) {
    speak({ title: safe(t.title), lines: t.lines.map(safe), buttons: `<button type="button" class="action" data-done="${safe(t.url)}">${fill("note_done")}</button><button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: words.note });
  }
  function finish(url) {
    const send = document.createElement("form");
    send.method = "post"; send.action = url;
    send.append(form.elements.csrfmiddlewaretoken.cloneNode());
    document.body.append(send);
    send.submit();
  }
  // The display takes turns twice, then stays with the greeting.
  function takeTurns() {
    const n = week(today);
    if (calm) return;
    const turns = [words.week_n.replace("{n}", n), ...(board.tasks.length ? [words.things.replace("{n}", board.tasks.length)] : []), words.ask_me, words.hello.replace("{name}", board.name)];
    [...turns, ...turns].forEach((text, i) => later(4 + i * 3.5, () => put(text)));
  }
  // The empty field writes what one could say, letter by letter, until somebody types.
  function examples(i) {
    if (i >= 2 * words.examples.length || field.value || !("claude" in page.dataset)) { field.placeholder = field.dataset.calm; return; }
    const text = words.examples[i % words.examples.length].replace("{name}", board.about);
    [...text].forEach((_, k) => later(k * 0.045, () => { field.placeholder = text.slice(0, k + 1); }));
    later(text.length * 0.045 + 2.6, () => examples(i + 1));
  }
  // Now and then it steps aside and has an idea. One click asks it; three ideas at most, and none after "no thanks".
  const aside = $(".idea"), stage = $(".talk-stage");
  function ideas() {
    const papers = board.tasks.find((x) => x.do === "phone"), marks = !papers && board.tasks.find((x) => x.do === "open"), file = board.tasks.find((x) => x.do === "upload"), near = board.tasks.filter((x) => x.do === "day");
    return [papers && ["idea_phone", { phone: papers }], file && ["idea_file", { upload: file.course }], marks && ["idea_marks", { ask: words.idea_marks_ask }], near.length && !board.teaches && !board.head && ["idea_plan", { ask: words.hints[2] }], board.teaches && board.about && ["idea_about", { ask: words.hints[2].replace("{name}", board.about) }], board.teaches ? ["idea_question", { ask: words.idea_question_ask }] : !board.head && ["idea_weak", { ask: words.idea_weak_ask }]].filter(Boolean);
  }
  function pop() {
    const list = ideas();
    if (!home || popped >= Math.min(3, list.length) || field.value) return;
    const [key, what] = list[popped];
    popped += 1;
    aside.innerHTML = `<button type="button" class="say" ${what.phone ? `data-phone="${what.phone.exam}" data-hand="${safe(what.phone.url)}"` : what.upload ? `data-pick="${what.upload}" data-kind="syllabus"` : `data-hint="${safe(what.ask)}"`}>${fill(key, { name: board.about })}</button><button type="button" class="no" data-no aria-label="${fill("no_thanks")}">×</button>`;
    aside.hidden = false;
    stage.classList.add("aside");
    act("found");
    later(11, () => { if (aside.matches(":hover, :focus-within")) return; hidePop(); later(6, pop); });
  }
  function hidePop() { aside.hidden = true; stage.classList.remove("aside"); }
  function openDay(date, { focus = false } = {}) {
    const d = day(date), items = on(date);
    chosen = date;
    if (d.getMonth() !== shown.getMonth() || d.getFullYear() !== shown.getFullYear()) { const back = d < shown; shown = new Date(d.getFullYear(), d.getMonth(), 1, 12); drawMonth(back ? -1 : 1); } else drawMonth();
    speak({
      title: safe(full(d)), lines: [`${week(d) >= 1 && week(d) <= board.weeks ? `${fill("week_n", { n: week(d) })}, ` : ""}${away(d)}`],
      html: items.length ? `<ul class="day-list">${items.map((i) => `<li class="${i.kind}"><span><b>${safe(course(i.course)?.code || "")}</b> ${safe(i.title)}<small>${fill(i.kind)}</small></span>${board.teaches && course(i.course)?.own ? `<button type="button" class="action quiet" data-remove="${i.id}" aria-label="${fill("delete")}: ${safe(i.title)}">${fill("delete")}</button>` : ""}</li>`).join("")}</ul>` : `<p>${fill("empty")}</p>`,
      buttons: `${board.teaches ? `<button type="button" class="action" data-form="${date}">${fill("add")}</button>` : ""}<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: dayName(d),
    });
    if (focus) month.querySelector(`[data-day="${date}"]`)?.focus({ preventScroll: true });
    // On a phone the bubble is above the month: bring it back into view.
    const box = bubble.getBoundingClientRect();
    if (box.top < 0) scrollTo({ top: scrollY + box.top - 130, behavior: calm ? "auto" : "smooth" });
  }
  function addForm(date) {
    speak({
      title: safe(full(day(date))),
      html: `<form class="add-day"><label>${fill("what")}<input type="text" name="title" maxlength="200" required autocomplete="off"></label><label>${fill("course")}<select name="course">${mine().map((c) => `<option value="${c.id}">${safe(c.code)}</option>`).join("")}</select></label><label>${fill("kind")}<select name="kind">${["homework", "exam", "project", "lecture"].map((k) => `<option value="${k}">${fill(k)}</option>`).join("")}</select></label><input type="hidden" name="date" value="${date}"><button type="submit" class="action">${fill("save")}</button></form>`,
      buttons: `<button type="button" class="action quiet" data-go="${date}">${fill("back")}</button>`, show: words.new_day,
    });
    bubble.querySelector("input").focus();
  }

  async function post(url, values = {}) {
    const body = values instanceof FormData ? values : new FormData();
    if (!(values instanceof FormData)) for (const [key, value] of Object.entries(values)) for (const v of [].concat(value)) body.append(key, v);
    body.set("csrfmiddlewaretoken", form.elements.csrfmiddlewaretoken.value);
    const answer = await fetch(url, { method: "POST", body, headers: { Accept: "application/json" } }).then((r) => (r.headers.get("content-type")?.includes("json") ? r.json() : null)).catch(() => null);
    if (!answer) return { problem: words.failed };
    if (answer.board) { board = answer.board; drawMonth(); drawCourses(); }
    return answer;
  }
  const trouble = (text) => { act(""); speak({ lines: [safe(text)], buttons: `<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: words.oops }); };
  async function change(url, values, then) { const answer = await post(url, values); if (answer.problem) trouble(answer.problem); else { then(answer); act("found"); } }

  // Files: choose, send, and for a syllabus read the days and show them before they count.
  function pick(id, kind = "") {
    if (!kind) {
      speak({ title: fill("upload"), lines: [safe(course(id).code)], buttons: Object.entries(words.kinds).map(([k, label]) => `<button type="button" class="action" data-pick="${id}" data-kind="${k}">${safe(label)}</button>`).join("") + `<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: words.which });
      page.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
      next.querySelector("button")?.focus({ preventScroll: true });
      return;
    }
    wanted = { id, kind };
    if (carried) { const file = carried; carried = null; send(file, wanted); return; }
    picker.accept = kind === "syllabus" ? "application/pdf,.pdf,image/*,.heic" : "";
    picker.value = "";
    picker.click();
  }
  async function send(file, { id, kind }) {
    if (fileDrop.isPicture(file)) { try { file = await fileDrop.asJpeg(file, page.dataset.picture, form.elements.csrfmiddlewaretoken.value); } catch { trouble(words.no_picture); return; } }
    speak({ html: `<p class="thinking">${fill("sending")}</p>`, lines: [], show: words.coming });
    act("signs");
    const body = new FormData();
    body.append("file", file);
    body.append("kind", kind);
    const answer = await post(`/offerings/${Number(id)}/files/`, body);
    if (answer.problem) { trouble(answer.problem); return; }
    if (kind === "syllabus" && "claude" in page.dataset) { read(answer.file); return; }
    act("");
    speak({ title: fill("saved_file"), lines: [safe(file.name)], buttons: `<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: words.done, tone: "good" });
    act("found");
  }
  async function read(file) {
    speak({ html: `<p class="thinking">${fill("reading")}</p><p>${fill("reading_more")}</p>`, show: words.i_read });
    act("signs");
    const now = turn, answer = await post(`/files/${Number(file)}/read/`);
    act("");
    if (now !== turn && !answer.days) return;
    if (answer.problem) { trouble(answer.problem); return; }
    ghosts = { ...answer, on: new Set(answer.days.map((_, i) => i)) };
    offer();
    const first = answer.days.find((d) => d.date >= board.today) || answer.days[0], d = day(first.date);
    shown = new Date(d.getFullYear(), d.getMonth(), 1, 12);
    drawMonth(1);
    act("found");
  }
  // A file dropped anywhere on the page. A picture first says what it is of; covers can come many at a time.
  fileDrop.listen({ stage: $(".talk-stage"), words, any: () => board.teaches, receive: (files) => receive(files), catching: (yes) => { if (yes) { homeTimers.forEach(clearTimeout); homeTimers = []; field.placeholder = field.dataset.calm; hide(); hidePop(); put(words.drop_here); act("catch"); } else { put(...display); act(""); } } });
  let dropped = [], asking = null;  // asking: the file the next typed question is about
  async function look(wish, question = "") {
    const now = turn + 1, body = new FormData();
    let file = asking;
    const tall = talk.offsetHeight;
    speak({ html: `<p class="thinking">${fill("looking")}</p>`, asked: question, show: words.hmm, keep: true });
    goToAda(tall);
    act("signs");
    try { if (fileDrop.isPicture(file)) file = await fileDrop.asJpeg(file, page.dataset.picture, form.elements.csrfmiddlewaretoken.value); } catch { act(""); asking = null; trouble(words.no_picture); return; }
    if (now !== turn) return;
    body.append("file", file); body.append("wish", wish); body.append("question", question); body.append("history", JSON.stringify(history));
    const answer = await post(page.dataset.look, body);
    if (now !== turn) return;
    act("");
    if (!answer.text) { asking = null; trouble(answer.problem || words.cover_errors.failed); return; }
    history = [...history, [question || words.looks.find(([key]) => key === wish)?.[1] || file.name, answer.text]].slice(-4);
    speak({ asked: question, lines: answer.text.split("\n").map(safe), buttons: words.looks.filter(([key]) => key !== wish).map(([key, label]) => `<button type="button" class="action" data-look="${key}">${safe(label)}</button>`).join("") + `<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: answer.says || words.here, keep: true });
    field.placeholder = words.ask_file;
    act("found");
  }
  // One file from an instructor: Ada first finds out what it is, and asks one question instead of eight.
  let known = null, listFor = 0;
  async function recognise(file) {
    speak({ html: `<p class="thinking">${fill("looking")}</p>`, lines: [], show: words.hmm, keep: true });
    act("signs");
    page.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
    const now = turn, body = new FormData();
    try { if (fileDrop.isPicture(file)) file = dropped[0] = await fileDrop.asJpeg(file, page.dataset.picture, form.elements.csrfmiddlewaretoken.value); } catch { act(""); trouble(words.no_picture); return; }
    body.append("file", file);
    const found = await post("/files/recognise/", body);
    if (now !== turn) return;
    act("");
    known = found;
    const key = (data, label) => `<button type="button" class="action" ${data}>${safe(label)}</button>`, other = `<button type="button" class="action quiet" data-other>${fill("something_else")}</button><button type="button" class="action quiet" data-home>${fill("leave")}</button>`;
    const kind = words.kinds[found.kind], itIs = safe((words.it_is[found.kind] || "").replace("{course}", found.code)), what = (title, lines, buttons, more = {}) => { speak({ title, lines, buttons: buttons + other, show: words.got_it, keep: true, ...more }); act("found"); next.querySelector("button")?.focus({ preventScroll: true }); };
    if (found.problem) { trouble(found.problem); return; }
    if (found.kind === "class_list") { roster(found); return; }
    if (found.kind === "mark_sheet") { what(fill(found.exams === 1 ? "form_one" : "form_title", { n: found.exams }), [fill(found.course ? "put_there" : "which_course")], (found.course ? [course(found.course)] : mine()).map((c) => key(`data-form-for="${c.id}"`, words.put_in.replace("{course}", c.code))).join("")); return; }
    if (found.kind === "exam_paper" && fileDrop.isPicture(file)) { choices(dropped, true); return; }
    if (!kind) { choices(dropped); return; }
    if (found.course) { what(itIs, [fill("put_there")], key(`data-pick="${found.course}" data-kind="${found.kind}" data-carry`, words.put_in.replace("{course}", found.code))); return; }
    if (found.taken) { what(itIs, [safe(found.taken)], ""); return; }
    if (found.code && found.kind === "syllabus") { what(itIs, [fill("not_yours")], key("data-setup", words.set_up.replace("{course}", found.code))); return; }
    what(safe(words.it_is_a[found.kind]), [found.code ? fill("not_yours_file", { course: found.code }) : fill("which_course")], mine().map((c) => key(`data-pick="${c.id}" data-kind="${found.kind}" data-carry`, c.code)).join(""));
  }
  // The faculty's form: what it changes in the course, then one press.
  async function formFor(id, sure) {
    const body = new FormData();
    body.append("file", dropped[0]);
    if (sure) body.append("sure", "1");
    speak({ html: `<p class="thinking">${fill(sure ? "sending" : "looking")}</p>`, lines: [], show: words.hmm, keep: true });
    const answer = await post(`/offerings/${id}/sheet/upload/`, body);
    if (answer.problem) { trouble(answer.problem); return; }
    if (sure) { location.href = answer.url; return; }
    speak({ title: fill("form_check", { course: course(id).code }), lines: answer.exams.flatMap((e) => [fill(e.marked ? "form_exam" : "form_blank", { exam: e.name, q: e.questions, s: e.marked }), ...(e.had && e.marked ? [fill("form_replaces", { n: e.had, exam: e.name })] : []), ...(e.over ? [fill("form_over", { n: e.over })] : [])]).concat(answer.beside ? [fill("form_beside", { n: answer.beside })] : []),
      buttons: `<button type="button" class="action" data-form-sure="${id}">${safe(words.put_in.replace("{course}", course(id).code))}</button><button type="button" class="action quiet" data-home>${fill("leave")}</button>`, show: words.got_it, keep: true });
    next.querySelector("button").focus({ preventScroll: true });
  }
  // A class list: how many are new in which course.
  function roster(found) {
    if (found.refused) { speak({ title: fill("students_n", { n: found.students }), lines: [fill("only_made_up")], buttons: `<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: words.oops }); return; }
    const chosen_ = listFor || found.course, some = found.classes.filter((c) => !chosen_ || c.id === chosen_), one_ = some.length === 1 ? some[0] : null;
    listFor = 0;
    const add = some.filter((c) => c.new).map((c) => `<button type="button" class="action" data-enroll="${c.id}">${fill(c.new === 1 ? "add_student" : "add_students", { n: c.new, course: c.code })}</button>`).join("");
    speak({
      title: fill("students_n", { n: found.students }),
      lines: [one_ ? (one_.new ? fill("list_for", { course: one_.code }) : fill("all_there", { course: one_.code })) : fill("which_course"), ...(one_ && one_.new && one_.there ? [fill("already_there", { n: one_.there })] : []), ...(one_?.other ? [fill("not_students", { n: one_.other })] : [])],
      buttons: `${add}<button type="button" class="action quiet" data-home>${fill("leave")}</button>`, show: words.got_it, keep: true,
    });
    act("found");
    next.querySelector("button")?.focus({ preventScroll: true });
  }
  function enroll(id) {
    const body = new FormData();
    body.append("file", dropped[0]);
    change(`/offerings/${Number(id)}/class/`, body, (answer) => { speak({ title: fill(answer.added === 1 ? "student_added" : "students_added", { n: answer.added, course: course(id).code }), buttons: `<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: words.done, tone: "good" }); });
  }
  // A course nobody runs yet: read the whole syllabus, show what would be set up, and set it up on one press.
  let fresh = null;
  async function readCourse() {
    let file = dropped[0];
    speak({ html: `<p class="thinking">${fill("reading")}</p><p>${fill("reading_more")}</p>`, show: words.i_read, keep: true });
    act("signs");
    const now = turn, body = new FormData();
    try { if (fileDrop.isPicture(file)) file = dropped[0] = await fileDrop.asJpeg(file, page.dataset.picture, form.elements.csrfmiddlewaretoken.value); } catch { act(""); trouble(words.no_picture); return; }
    body.append("file", file);
    const found = await post("/courses/read/", body);
    if (now !== turn) return;
    act("");
    if (found.problem) { trouble(found.problem); return; }
    fresh = { token: found.token, file, code: found.code };
    const total = found.grading.reduce((a, g) => a + Number(g.percent), 0), share = (n) => (lang.startsWith("tr") ? `%${one.format(n)}` : `${one.format(n)}%`);
    speak({
      title: `${safe(found.code)} ${safe(found.title)}`,
      lines: [`${safe(found.term)}, ${fill("ects_n", { n: found.ects })}`, found.old ? fill("old_days") : found.weeks + found.days ? fill("weeks_days", { weeks: found.weeks, days: found.days }) : fill("no_days"), ...(found.outcomes.length ? [fill(found.from_catalogue ? "outcomes_catalogue" : "outcomes_file", { n: found.outcomes.length })] : [])],
      html: found.grading.length ? `<ul class="new-course">${found.grading.map((g) => `<li><span>${safe(g.name)}</span><b>${safe(share(g.percent))}</b></li>`).join("")}</ul>${Math.abs(total - 100) > 0.01 ? `<p>${fill("not_hundred", { n: share(total) })}</p>` : ""}` : `<p>${fill("no_grading")}</p>`,
      buttons: `<button type="button" class="action" data-build>${fill("set_up", { course: found.code })}</button><button type="button" class="action quiet" data-home>${fill("leave")}</button>`, show: found.code, keep: true,
    });
    act("found");
    next.querySelector("button").focus({ preventScroll: true });
  }
  async function build() {
    const body = new FormData(), { file, token, code } = fresh;
    body.append("file", file);
    body.append("token", token);
    speak({ html: `<p class="thinking">${fill("sending")}</p>`, show: words.coming, keep: true });
    await change("/courses/new/", body, (answer) => {
      speak({ title: fill("course_ready", { course: code }), lines: [answer.now ? fill("next_class") : fill("later_term", { term: answer.term })],
        buttons: `${answer.now ? `<button type="button" class="action" data-class="${answer.course}">${fill("class_list")}</button>` : ""}<a class="action" href="${safe(answer.weights)}">${fill("weights")}</a><a class="action" href="${safe(answer.syllabus)}">${fill("syllabus")}</a><button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: words.done, tone: "good" });
    });
  }
  // The two keys under "Your courses": a syllabus for a new course, a list for a class.
  function choose(accept, then) {
    const input = document.createElement("input");
    input.type = "file"; input.accept = accept;
    input.addEventListener("change", () => { if (input.files.length) { dropped = [...input.files]; then(dropped[0]); } });
    input.click();
  }
  const newCourse = () => choose("application/pdf,.pdf,image/*,.heic", () => { page.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" }); readCourse(); });
  const classFor = (id) => choose(".xlsx,.csv", (file) => { listFor = id; recognise(file); });
  function receive(files) {
    dropped = files;
    if (board.teaches && files.length === 1) { listFor = 0; recognise(files[0]); return; }
    choices(files);
  }
  function choices(files, papers = false) {
    dropped = files;
    const pictures = files.every(fileDrop.isPicture), name = files.length > 1 ? fill("files_n", { n: files.length }) : safe(files[0].name), claude = "claude" in page.dataset;
    const button = (data, label) => `<button type="button" class="action" ${data}>${safe(label)}</button>`;
    // Exams that have been held and have no marks yet; before any was held, all of them.
    const open = !board.teaches ? [] : mine().flatMap((c) => c.work.filter((w) => !w.graded && w.exam).map((w) => ({ ...w, code: c.code }))), held = open.filter((w) => w.held && w.held <= board.today);
    const exams = pictures && claude ? (held.length ? held : open).map((w) => button(`data-cover="${w.id}"`, words.is_cover.replace("{what}", `${w.code} ${w.name}`))) : [];
    const kinds = papers && exams.length ? [] : Object.entries(words.kinds).filter(([kind]) => files.length === 1 && (kind !== "syllabus" || claude)).flatMap(([kind, label]) => (pictures && !["syllabus", "material"].includes(kind) ? [] : [[kind, label]]));
    const keep = !board.teaches ? [] : kinds.flatMap(([kind, label]) => mine().map((c) => button(`data-pick="${c.id}" data-kind="${kind}" data-carry`, `${c.code}, ${label}`)));
    const about = files.length === 1 && claude && (pictures || fileDrop.isPdf(files[0])) ? words.looks.map(([wish, label]) => button(`data-look="${wish}"`, label)) : [];
    if (![...exams, ...keep, ...about].length) { trouble(board.teaches || files.length > 1 ? words.one_file : words.only_pictures); return; }
    asking = about.length ? files[0] : null;
    speak({ title: fill(board.teaches ? "what_is_it" : "what_with_it"), lines: [name, ...(board.teaches ? [] : [fill("not_kept")])], buttons: [...exams, ...keep, ...about].join("") + `<button type="button" class="action quiet" data-home>${fill("leave")}</button>`, show: words.got_it, keep: true });
    if (asking) field.placeholder = words.ask_file;
    page.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
    next.querySelector("button").focus({ preventScroll: true });
  }
  const sessions = new Map();  // exam -> its table: photos dropped here and papers read with the phone go to the same one
  const nameOf = (exam) => board.courses.flatMap((c) => c.work.map((w) => [w.id, `${c.code} ${w.name}`])).find(([id]) => id === exam)?.[1] || "";
  async function connect(exam) {
    if (!sessions.has(exam)) {
      const made = await post(`/assessments/${exam}/scan/phone/`);
      if (!made.table) return null;
      sessions.set(exam, { ...made, last: null });
    }
    return sessions.get(exam);
  }
  const paper = (r, labels) => {
    const look = labels.filter((_, i) => !r.edited.includes(i) && (r.scores[i] === null || r.confidence[i] < 0.9)).join(", ");
    return `<li><b>${safe(r.name || r.student)} ${one.format(r.scores.reduce((a, s) => a + (s || 0), 0))}</b> ${r.scores.map((s, i) => `${safe(labels[i])}: ${s === null ? "–" : one.format(s)}`).join(", ")}${look ? `<small class="look">${fill("look_at", { parts: look })}</small>` : ""}</li>`;
  };
  const sheetsButton = (exam) => `<button type="button" class="action" data-sheets="${exam}">${fill("to_sheets")}</button>`;
  // The code to scan, then every paper as the phone reads it.
  async function phone(exam, hand = "") {
    speak({ html: `<p class="thinking">${fill("thinking")}</p>`, show: words.hmm });
    let now = turn;
    const table = await connect(exam);
    if (now !== turn) return;
    if (!table) { trouble(words.connect_failed); return; }
    speak({
      title: fill("connect"), lines: [nameOf(exam), fill("connect_how")], html: `<div class="phone-code">${table.qr}</div><p class="papers-title" role="status">${fill("waiting_papers")}</p><ul class="covers-read"></ul>`,
      buttons: `<a class="action" href="${safe(table.table)}">${fill("open_table")}</a>${hand ? `<a class="action" href="${safe(hand)}">${fill("by_hand")}</a>` : ""}<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: words.scan_me,
    });
    act("invite");
    page.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
    now = turn;
    let seen = -1, before = "";
    while (now === turn && bubble.isConnected) {
      const data = await fetch(table.rows, { headers: { Accept: "application/json" } }).then((answer) => (answer.ok ? answer.json() : null)).catch(() => null);
      if (now !== turn) return;
      const key = JSON.stringify(data?.rows);
      if (data && key !== before) {
        before = key;
        table.last = data;
        const n = data.rows.length;
        bubble.querySelector(".covers-read").innerHTML = data.rows.map((row) => paper(row, data.labels)).join("");
        if (n) {
          bubble.querySelector("h2").innerHTML = fill("covers_done", { n, what: nameOf(exam) });
          bubble.querySelector(".papers-title").hidden = true;
          bubble.querySelectorAll(":scope > p:not(.papers-title, .did)").forEach((line) => { line.hidden = true; });
          bubble.querySelector(".phone-code").classList.add("small");
          if (!next.querySelector("[data-sheets]")) next.insertAdjacentHTML("afterbegin", sheetsButton(exam));
          put(words.papers.replace("{n}", n), "good");
          if (n > seen) act("found");
        }
        seen = n;
      }
      await new Promise((done) => setTimeout(done, 2000));
    }
  }
  async function toSheets(exam) {
    const table = sessions.get(exam);
    if (!table?.last?.rows.length) return;
    const done = await googleSheet(table.file);
    put(done ? words.ready : words.oops, done ? "good" : "low");
  }
  async function covers(exam) {
    const files = dropped, csrf = form.elements.csrfmiddlewaretoken.value;
    const name = board.courses.flatMap((c) => c.work.map((w) => [w.id, `${c.code} ${w.name}`])).find(([id]) => id === exam)[1], rows = files.map(() => null);
    const line = (row, file) => (!row ? `<li>${safe(file.name)}</li>` : row.error ? `<li class="look">${safe(file.name)}: ${safe(words.cover_errors[row.error] || words.cover_errors.failed)}</li>`
      : `<li><b>${safe(row.found.name || row.found.number || file.name)} ${one.format(row.sum)}</b> ${row.found.parts.map((p) => `${safe(p.part)}: ${p.mark === null ? "–" : one.format(p.mark)}`).join(", ")}${row.look ? `<small class="look">${fill("look_at", { parts: row.look })}</small>` : ""}</li>`);
    const list = () => `<ul class="covers-read">${files.map((file, i) => line(rows[i], file)).join("")}</ul>`;
    speak({ html: `<p class="thinking">${fill("reading_covers")}</p>${list()}`, show: words.i_read });
    act("signs");
    const now = turn;
    const urls = await connect(exam);
    if (!urls) { trouble(words.failed); return; }
    const one_ = async (file, i) => {
      let row;
      try { row = await coverReader.send(await fileDrop.canvasOf(file, page.dataset.picture, csrf), urls, csrf); } catch { row = { error: "picture" }; }
      if (row.found) { row.sum = row.found.parts.reduce((a, p) => a + (p.mark || 0), 0); row.look = row.found.parts.filter((p) => p.confidence < 0.9).map((p) => p.part).join(", "); }
      rows[i] = row;
      if (now === turn) { bubble.querySelector(".covers-read").outerHTML = list(); put(`${rows.filter(Boolean).length} / ${files.length}`); }
    };
    await one_(files[0], 0);  // the first paper says what the parts are
    for (let i = 1; i < files.length; i += 2) await Promise.all(files.slice(i, i + 2).map((file, k) => one_(file, i + k)));
    if (now !== turn) return;
    const good = rows.filter((row) => row.found).length;
    urls.last = await fetch(urls.rows).then((answer) => answer.json()).catch(() => null);
    if (now !== turn) return;
    speak({ title: good ? fill("covers_done", { n: good, what: name }) : fill("covers_none"), html: list(), buttons: `${good ? `${sheetsButton(exam)}<a class="action" href="${safe(urls.table)}">${fill("open_table")}</a>` : ""}<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: good === 1 ? words.points.replace("{n}", one.format(rows.find((row) => row.found).sum)) : good ? words.papers.replace("{n}", good) : words.oops, tone: good ? "good" : "low" });
    act(good ? "found" : "");
  }
  function offer() {
    const { days, course: id } = ghosts;
    speak({
      title: fill("found", { n: days.length, course: course(id).code }), lines: [fill("look")],
      html: `<div class="found">${days.map((d, i) => `<label class="${d.kind}"><input type="checkbox" data-found="${i}"${ghosts.on.has(i) ? " checked" : ""}><span>${safe(say(day(d.date), { day: "numeric", month: "short" }))}</span> <b>${safe(d.title_tr && lang.startsWith("tr") ? d.title_tr : d.title)}</b></label>`).join("")}</div>`,
      buttons: `<button type="button" class="action" data-put>${fill("put", { n: ghosts.on.size })}</button><button type="button" class="action quiet" data-leave>${fill("leave")}</button>`, show: words.days_n.replace("{n}", days.length), tone: "good",
    });
  }

  // Questions.
  async function ask(question) {
    field.value = "";
    if (!("claude" in page.dataset)) { welcome(fill("no_claude")); return; }
    const tall = talk.offsetHeight;
    speak({ html: `<p class="thinking">${fill("thinking")}</p>`, asked: question, show: words.hmm });
    goToAda(tall);
    act("signs");
    const now = turn, answer = await post(page.dataset.ask, { question, history: JSON.stringify(history) });
    if (now !== turn) return;
    act("");
    if (!answer.text) { welcome(fill("no_claude")); return; }
    history = [...history, [question, answer.text]].slice(-4);
    window.ada.remember(history);
    window.ada.draft(answer.message, form);
    if (answer.show && day(answer.show).getMonth() !== shown.getMonth()) { const d = day(answer.show); shown = new Date(d.getFullYear(), d.getMonth(), 1, 12); drawMonth(1); }
    if (answer.show) glow(answer.show);
    speak({ asked: question, lines: [safe(answer.text)], buttons: `${answer.changes.map((c) => (c.phone ? `<button type="button" class="action" data-phone="${Number(c.phone)}">${safe(c.label)}</button>` : c.do === "open" ? `<a class="action" href="${safe(c.url)}">${safe(c.label)}</a>` : c.do === "upload" ? `<button type="button" class="action" data-pick="${c.course}" data-kind="${safe(c.kind)}">${safe(c.label)}</button>` : `<button type="button" class="action" data-token="${safe(c.token)}" data-at="${safe(c.day)}">${safe(c.label)}</button>`)).join("")}<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: answer.says || words.here });
    if (answer.changes.length) act("found");
  }
  function glow(date) {
    const cell = month.querySelector(`[data-day="${CSS.escape(date)}"]`);
    if (cell && !calm) cell.animate([{ transform: "scale(1)" }, { transform: "scale(1.07)" }, { transform: "scale(1)" }], { duration: 520, easing: "ease-in-out", iterations: 2 });
  }

  page.addEventListener("click", (event) => {
    const b = event.target.closest("button");
    if (!b || b.type === "submit" || b.closest(".term-courses")) return;
    const d = b.dataset;
    if (d.turn) { shown = d.turn === "0" ? new Date(today.getFullYear(), today.getMonth(), 1, 12) : new Date(shown.getFullYear(), shown.getMonth() + Number(d.turn), 1, 12); hide(); drawMonth(Number(d.turn)); }
    else if ("mine" in d) { onlyMine = d.mine === "1"; try { localStorage.setItem("aculator-only-mine", onlyMine ? "1" : "0"); } catch { /* private window */ } nameMine(); hide(); drawMonth(); }
    else if (d.day) { hide(); openDay(d.day, { focus: true }); }
    else if (d.week) showWeek(Number(d.week));
    else if (d.go) openDay(d.go);
    else if (d.open) location.href = d.open;
    else if (d.note) note(board.tasks[Number(d.note)]);
    else if (d.done) finish(d.done);
    else if ("choose" in d) fileDrop.choose(receive, board.teaches);
    else if (d.look) look(d.look);
    else if ("other" in d) choices(dropped);
    else if ("setup" in d) readCourse();
    else if ("build" in d) build();
    else if (d.enroll) enroll(Number(d.enroll));
    else if (d.class) classFor(Number(d.class));
    else if (d.formFor) formFor(Number(d.formFor));
    else if (d.formSure) formFor(Number(d.formSure), true);
    else if (d.cover) covers(Number(d.cover));
    else if (d.phone) phone(Number(d.phone), d.hand);
    else if (d.sheets) toSheets(Number(d.sheets));
    else if (d.pick) { carried = "carry" in d ? dropped[0] : null; pick(Number(d.pick), d.kind); }
    else if (d.hint) ask(d.hint);
    else if ("no" in d) { popped = 99; hidePop(); }
    else if ("home" in d) { ghosts = null; welcome(); drawMonth(); }
    else if (d.form) addForm(d.form);
    else if (d.remove) change(`/calendar/${Number(d.remove)}/`, { delete: 1 }, () => openDay(chosen));
    else if (d.token) { b.disabled = true; change(page.dataset.change, { token: d.token }, () => { const label = b.textContent; b.remove(); type(words.done, "good"); bubble.insertAdjacentHTML("beforeend", `<p class="did">${fill("done")} ${safe(label)}</p>`); if (d.at) { const at = day(d.at); shown = new Date(at.getFullYear(), at.getMonth(), 1, 12); drawMonth(); glow(d.at); } }); }
    else if ("put" in d) { const n = ghosts.on.size, file = ghosts.file, chosenDays = [...ghosts.on]; ghosts = null; change(`/files/${Number(file)}/days/`, { day: chosenDays }, () => welcome(fill("saved", { n }))); }
    else if ("leave" in d) { ghosts = null; drawMonth(); welcome(); }
    else if (d.moveItem) change(`/calendar/${Number(d.moveItem)}/`, { date: d.to }, () => { openDay(d.to); glow(d.to); });
    else if (d.file) change(`/files/${Number(d.file)}/delete/`, {}, () => welcome(fill("gone")));
  });
  list.addEventListener("click", (event) => {
    const b = event.target.closest("button");
    if (!b) return;
    if (b.dataset.pick) pick(Number(b.dataset.pick));
    else if (b.dataset.editFile) editFile(Number(b.dataset.editFile));
    else if ("cancelFile" in b.dataset) drawCourses();
    else if (b.dataset.class) classFor(Number(b.dataset.class));
    else if (b.dataset.read) { page.scrollIntoView({ block: "start" }); read(b.dataset.read); }
    else if (b.dataset.dropFile) {
      const file = board.courses.flatMap((c) => c.files).find((f) => f.id === Number(b.dataset.dropFile));
      speak({ title: fill("sure"), lines: [safe(file.name), ...(file.days ? [fill("file_days", { n: file.days })] : [])], buttons: `<button type="button" class="action" data-file="${file.id}">${fill("yes_delete")}</button><button type="button" class="action quiet" data-home>${fill("keep")}</button>`, show: words.sure });
      page.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
      next.querySelector("button").focus({ preventScroll: true });
    }
  });
  $("[data-new-course]")?.addEventListener("click", newCourse);
  picker.addEventListener("change", () => { if (picker.files[0] && wanted) send(picker.files[0], wanted); });
  bubble.addEventListener("change", (event) => {
    const i = event.target.dataset.found;
    if (i === undefined) return;
    if (event.target.checked) ghosts.on.add(Number(i)); else ghosts.on.delete(Number(i));
    next.querySelector("[data-put]").textContent = words.put.replace("{n}", ghosts.on.size);
    type(words.days_n.replace("{n}", ghosts.on.size), "good");
    drawMonth();
  });
  bubble.addEventListener("submit", (event) => { event.preventDefault(); const body = new FormData(event.target), at = body.get("date"); change(page.dataset.add, body, () => { openDay(at); glow(at); }); });
  field.addEventListener("input", () => { if (home) { homeTimers.forEach(clearTimeout); homeTimers = []; hidePop(); } });
  form.addEventListener("submit", (event) => { event.preventDefault(); const q = field.value.trim(); if (q && asking) { field.value = ""; look("", q); } else if (q) ask(q); });

  function showWeek(n) {
    const monday = plus(start, (n - 1) * 7), items = [0, 1, 2, 3, 4, 5, 6].flatMap((i) => on(iso(plus(monday, i))));
    speak({ title: fill("week_n", { n }), lines: [`${safe(say(monday, { day: "numeric", month: "long" }))} – ${safe(say(plus(monday, 6), { day: "numeric", month: "long" }))}`], html: items.length ? `<ul class="day-list">${items.map((i) => `<li class="${i.kind}"><button type="button" class="task" data-go="${i.date}"><b>${safe(course(i.course)?.code || "")}</b> ${safe(i.title)}<small>${safe(say(day(i.date), { weekday: "long" }))}</small></button></li>`).join("")}</ul>` : `<p>${fill("empty")}</p>`, buttons: `<button type="button" class="action quiet" data-home>${fill("back")}</button>`, show: words.week_n.replace("{n}", n) });
  }

  // Under the mouse: a day tells what is in it, a week lights its row, a course lights its days.
  let waiting;
  const hide = () => { if (!tip.hidden) put(...display); tip.hidden = true; clearTimeout(waiting); };
  function peek(cell) {
    const date = cell.dataset.day, items = on(date), maybe = ghosts ? ghosts.days.filter((g, i) => g.date === date && ghosts.on.has(i)) : [];
    if (!items.length && !maybe.length) { hide(); return; }
    const d = day(date);
    tip.innerHTML = `<p class="when">${safe(full(d))}<span>${away(d)}</span></p>${items.map((i) => `<p class="${i.kind}"><b>${safe(course(i.course)?.code || "")}</b> ${safe(i.title)}<small>${fill(i.kind)}</small></p>`).join("")}${maybe.map((g) => `<p class="ghost">${safe(g.title_tr && lang.startsWith("tr") ? g.title_tr : g.title)}<small>${fill(g.kind)}</small></p>`).join("")}`;
    tip.hidden = false;
    put(away(d));
    const box = cell.getBoundingClientRect(), side = tip.offsetParent.getBoundingClientRect(), width = tip.offsetWidth, height = tip.offsetHeight;
    const above = box.top > height + 24;
    tip.style.left = `${Math.max(0, Math.min(side.width - width, box.left - side.left + box.width / 2 - width / 2))}px`;
    tip.style.top = `${above ? box.top - side.top - height - 10 : box.bottom - side.top + 10}px`;
    if (!calm) tip.animate([{ transform: `translateY(${above ? 6 : -6}px)` }, { transform: "none" }], { duration: 160, easing: "ease-out" });
  }
  month.addEventListener("pointerover", (event) => {
    if (event.pointerType === "touch") return;
    const cell = event.target.closest(".day"), w = event.target.closest("[data-week]");
    month.querySelectorAll(".in-week").forEach((el) => el.classList.remove("in-week"));
    if (w) { let el = w; for (let i = 0; i < 8 && el; i += 1) { el.classList.add("in-week"); el = el.nextElementSibling; } }
    if (!cell) { hide(); return; }
    clearTimeout(waiting);
    waiting = setTimeout(() => peek(cell), 90);
  });
  month.addEventListener("pointerleave", () => { hide(); month.querySelectorAll(".in-week").forEach((el) => el.classList.remove("in-week")); });
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") { hide(); hidePop(); } });
  const light = (id) => { if (lit === id) return; lit = id; month.querySelectorAll(".day").forEach((cell) => { const has = on(cell.dataset.day).some((i) => i.course === id); cell.classList.toggle("lit", Boolean(id) && has); cell.classList.toggle("dim", Boolean(id) && !has); }); };
  list.addEventListener("pointerover", (event) => light(Number(event.target.closest("[data-course]")?.dataset.course) || null));
  list.addEventListener("pointerleave", () => light(null));

  month.addEventListener("keydown", (event) => {
    const cell = event.target.closest(".day"), step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key];
    if (!cell || !step) return;
    event.preventDefault();
    const d = plus(day(cell.dataset.day), step), key = iso(d);
    if (!month.querySelector(`[data-day="${key}"]`)) { shown = new Date(d.getFullYear(), d.getMonth(), 1, 12); drawMonth(Math.sign(step)); }
    month.querySelectorAll('.day[tabindex="0"]').forEach((el) => { el.tabIndex = -1; });
    const other = month.querySelector(`[data-day="${key}"]`);
    other.tabIndex = 0;
    other.focus();
    peek(other);
  });

  // An instructor can drag a hand-in or an exam to another day; it asks before it moves.
  month.addEventListener("dragstart", (event) => { const e = event.target.closest?.("[data-item]"); if (!e) { event.preventDefault(); return; } dragged = board.items.find((i) => i.id === Number(e.dataset.item)); event.dataTransfer.effectAllowed = "move"; event.dataTransfer.setData("text/plain", dragged.title); hide(); });
  month.addEventListener("dragover", (event) => { const cell = event.target.closest(".day"); if (!dragged || !cell) return; event.preventDefault(); month.querySelector(".over")?.classList.remove("over"); cell.classList.add("over"); });
  month.addEventListener("dragend", () => { dragged = null; month.querySelector(".over")?.classList.remove("over"); });
  month.addEventListener("drop", (event) => {
    const cell = event.target.closest(".day");
    if (!dragged || !cell) return;
    event.preventDefault();
    const to = cell.dataset.day, what = dragged;
    cell.classList.remove("over");
    dragged = null;
    if (to === what.date) return;
    speak({ title: fill("drop", { what: `${course(what.course).code} ${what.title}`, day: full(day(to)) }), buttons: `<button type="button" class="action" data-move-item="${what.id}" data-to="${to}">${fill("move")}</button><button type="button" class="action quiet" data-home>${fill("keep")}</button>`, show: dayName(day(to)) });
  });

  field.dataset.calm = field.placeholder;
  drawMonth();
  drawCourses();
  welcome();
})();
