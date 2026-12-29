// The mark sheet: an exam per tab, questions across, levels and marks below, as in the faculty's form.
// Every change is drawn first and saved behind it; Ada says the one thing that helps most now.
"use strict";
(() => {
  const root = document.querySelector(".gsheet");
  if (!root) return;
  const $ = (s) => root.querySelector(s), words = JSON.parse(document.getElementById("sheet-words").textContent), lang = document.documentElement.lang;
  const canvas = $("canvas"), bubble = $(".bubble"), next = $(".talk-next"), form = $(".skills-ask"), field = form.elements.question, tabs = $(".gtabs"), bar = $(".gbar"), panel = $(".gwrap"), status = $(".gsaved");
  const closed = "closed" in root.dataset, calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const safe = (text) => String(text ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const fill = (key, values = {}) => safe(words[key]).replace(/\{(\w+)\}/g, (_, name) => safe(values[name]));
  const one = new Intl.NumberFormat(lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 }), plain = new Intl.NumberFormat(lang, { maximumFractionDigits: 2, useGrouping: false });
  const show = (n) => (n === null || n === undefined ? "" : typeof n === "number" ? plain.format(n) : n);
  const read = (text) => { const t = String(text).trim().replace(",", "."); return t === "" ? null : /^-?\d+(\.\d+)?$/.test(t) ? Math.round(Number(t) * 100) / 100 : NaN; };
  const icon = (name) => `<svg class="icon" aria-hidden="true"><use href="${safe(root.dataset.icons)}#${name}"/></svg>`;
  const button = (data, label, quiet) => `<button type="button" class="action${quiet ? " quiet" : ""}" ${data}>${safe(label)}</button>`;
  const copyOf = (value) => JSON.parse(JSON.stringify(value));

  // The sheet as the page works with it: every question and row has a key of its own, so nothing slips when one goes.
  let uid = 0, sheet, open = 0, history = [], future = [], talkHistory = window.ada.memory(), said = null, bad = null;
  const kept = new Map();  // exam id -> what the server has
  function own(exam, before) {
    const questions = exam.questions.map((q, i) => ({ ...q, los: { ...q.los }, u: before?.questions[i]?.u ?? `q${uid += 1}` }));
    const old = new Map((before?.rows || []).map((r) => [r.key, r.u]));
    return { ...exam, questions, rows: exam.rows.map((r) => ({ ...r, u: old.get(r.key) ?? `r${uid += 1}`, scores: Object.fromEntries(questions.map((q, i) => [q.u, r.scores[i] ?? null])), unsure: r.unsure.map((i) => questions[i].u) })) };
  }
  function take(found) {
    const before = sheet;
    sheet = { ...found, exams: found.exams.map((e) => own(e, before?.exams.find((b) => b.id === e.id))) };
    kept.clear();
    for (const exam of sheet.exams) kept.set(exam.id, copyOf(exam));
  }
  const exam = () => sheet.exams.find((e) => e.id === open);

  // Scores, the way gradebook.py counts them.
  const has = (r, e) => r.absent || e.questions.some((q) => r.scores[q.u] !== null);
  const got = (r, q) => (r.absent ? 0 : typeof r.scores[q.u] === "number" ? r.scores[q.u] : 0);
  const totalOf = (r, e) => { const full = e.questions.reduce((a, q) => a + q.max, 0); return has(r, e) && full ? (e.questions.reduce((a, q) => a + got(r, q), 0) / full) * 100 : e.questions.length ? null : r.total; };
  function loOf(r, e, lo) {
    if (!has(r, e)) return r.total;
    const most = e.questions.reduce((a, q) => a + (q.los[lo] || 0) * q.max, 0);
    return most ? (e.questions.reduce((a, q) => a + (q.los[lo] || 0) * got(r, q), 0) / most) * 100 : totalOf(r, e);
  }
  const mean = (values) => { const some = values.filter((v) => v !== null && v !== undefined); return some.length ? some.reduce((a, b) => a + b, 0) / some.length : null; };
  const measured = (e, lo) => e.questions.some((q) => q.los[lo]);
  const examLo = (e, lo) => (measured(e, lo) ? mean(e.rows.filter((r) => has(r, e)).map((r) => loOf(r, e, lo))) : null);
  function people() {
    const all = new Map();
    for (const e of sheet.exams) for (const r of e.rows) if ((r.name || r.number) && !all.has(r.key)) all.set(r.key, r);
    return [...all.values()].map((r) => {
      const los = Object.fromEntries(sheet.los.map(({ code }) => {
        let up = 0, down = 0;
        for (const e of sheet.exams) { const w = e.weights[code] || 0, row = e.rows.find((x) => x.key === r.key), v = w && row ? loOf(row, e, code) : null; if (v !== null) { up += w * v; down += w; } }
        for (const a of sheet.other) { const w = a.weights[code] || 0, v = a.totals[r.key]; if (w && v !== undefined) { up += w * v; down += w; } }
        return [code, down ? up / down : null];
      }));
      return { key: r.key, name: r.name || r.number, los, pos: Object.fromEntries(sheet.pos.map(({ code }) => [code, poOf(code, los)])) };
    }).sort((a, b) => a.name.localeCompare(b.name, lang, { numeric: true }));
  }
  function poOf(po, los) {
    let up = 0, down = 0;
    for (const [lo, level] of Object.entries(sheet.matrix[po] || {})) if (los[lo] !== null && los[lo] !== undefined) { up += level * los[lo]; down += level; }
    return down ? up / down : null;
  }
  const score = (v) => (v === null || v === undefined ? "" : `<b class="${Math.round(v * 10) / 10 < sheet.target ? "low" : ""}">${one.format(v)}</b>`);

  // Drawing changes what is there instead of putting new boxes in: a click that ends the typing in one box must still reach the next.
  function morph(old, now) {
    const a = [...old.childNodes], b = [...now.childNodes];
    b.forEach((to, i) => {
      const from = a[i];
      if (!from) old.append(to);
      else if (from.nodeName !== to.nodeName || from.dataset?.do !== to.dataset?.do) from.replaceWith(to);
      else if (from.nodeType !== 1) { if (from.data !== to.data) from.data = to.data; } else {
        for (const { name } of [...from.attributes]) if (!to.hasAttribute(name)) from.removeAttribute(name);
        for (const { name, value } of to.attributes) if (from.getAttribute(name) !== value) from.setAttribute(name, value);
        morph(from, to);
        if (from.matches("input, textarea")) { if (from.value !== to.value) from.value = to.value; from.checked = to.checked; }
      }
    });
    a.slice(b.length).forEach((node) => node.remove());
  }
  const redraw = (place, html) => { const fresh = document.createElement("template"); fresh.innerHTML = html; morph(place, fresh.content); };
  const cell = (r, c, value, label, more = "") => `<input class="g" data-r="${r}" data-c="${c}" value="${safe(show(value))}" aria-label="${safe(label)}" autocomplete="off" spellcheck="false"${closed ? " readonly" : ""}${more}>`;
  const bin = (data, what) => (closed ? "" : `<button type="button" class="gicon" ${data} title="${fill("remove", { what })}" aria-label="${fill("remove", { what })}">${icon("bin")}</button>`);
  function drawTabs() {
    redraw(tabs, `${sheet.exams.map((e) => `<button type="button" role="tab" aria-controls="gpanel" aria-selected="${e.id === open}" tabindex="${e.id === open ? 0 : -1}" data-tab="${e.id}">${safe(e.name)}</button>`).join("")}<button type="button" role="tab" aria-controls="gpanel" aria-selected="${open === 0}" tabindex="${open === 0 ? 0 : -1}" data-tab="0">${fill("results")}</button>`);
  }
  function drawBar() {
    const e = exam(), key = (name, label, off) => `<button type="button" class="gicon" data-do="${name}" title="${fill(label)}" aria-label="${fill(label)}"${off ? " disabled" : ""}>${icon(name)}</button>`;
    redraw(bar, `${e ? `<label>${fill("exam")}<input class="gname" data-of="name" value="${safe(e.name)}" maxlength="100"${closed ? " readonly" : ""}></label><label>${fill("share")}<input class="gshare" data-of="percent" inputmode="decimal" value="${safe(show(e.percent))}"${closed ? " readonly" : ""}></label><label>${fill("day")}<input type="date" data-of="held" value="${safe(e.held)}"${closed ? " readonly" : ""}></label>` : ""}${closed ? "" : `<span class="gkeys">${key("undo", "undo", !history.length)}${key("redo", "redo", !future.length)}${e ? `<button type="button" class="gicon" data-do="delete" title="${fill("delete_exam")}" aria-label="${fill("delete_exam")}">${icon("bin")}</button>` : ""}<button type="button" class="action" data-do="add-exam">${fill("add_exam")}</button>${e && "phone" in root.dataset ? `<a class="action" href="${safe(e.scan)}">${fill("phone")}</a>` : ""}</span>`}`);
  }
  function draw() {
    const at = document.activeElement?.closest?.(".g"), spot = at && [at.dataset.r, at.dataset.c], scroll = [panel.scrollLeft, panel.scrollTop];
    drawTabs(); drawBar();
    redraw(panel, open ? grid(exam()) : results());
    panel.setAttribute("aria-label", open ? exam().name : words.results);
    [panel.scrollLeft, panel.scrollTop] = scroll;
    if (spot) panel.querySelector(`.g[data-r="${spot[0]}"][data-c="${CSS.escape(spot[1])}"]`)?.focus({ preventScroll: true });
  }
  function grid(e) {
    const n = e.questions.length;
    if (!n) return closed ? "" : `<p class="gstart">${button('data-do="add-question"', words.add_question)}${button('data-do="upload"', document.querySelector('.gmore [data-do="upload"]').textContent)}</p>`;
    const sum = e.questions.reduce((a, q) => a + q.max, 0);
    const head = `<tr class="gq"><th class="gno" scope="col">${fill("number")}</th><th class="gwho" scope="col">${fill("question")}</th>${e.questions.map((q, i) => `<th scope="col"><span>${cell("name", q.u, q.name, `${words.question} ${i + 1}`, ' maxlength="40"')}${bin(`data-bin-q="${q.u}"`, q.name)}</span></th>`).join("")}<th scope="col">${fill("total")}</th><th class="gadd">${closed ? "" : `<button type="button" class="gicon" data-do="add-question" title="${fill("add_question")}" aria-label="${fill("add_question")}">${icon("plus")}</button>`}</th></tr>`;
    const topic = `<tr class="gt"><td></td><th scope="row">${fill("topic")}</th>${e.questions.map((q) => `<td><textarea class="g" rows="4" data-r="topic" data-c="${q.u}" aria-label="${safe(q.name)}, ${fill("topic")}" maxlength="150"${closed ? " readonly" : ""}>${safe(q.topic)}</textarea></td>`).join("")}<td></td><td></td></tr>`;
    const points = `<tr class="gp"><td></td><th scope="row">${fill("points")}</th>${e.questions.map((q) => `<td>${cell("max", q.u, q.max, `${q.name}, ${words.points}`, ' inputmode="decimal"')}</td>`).join("")}<td class="gsum">${show(sum)}</td><td></td></tr>`;
    const los = sheet.los.map(({ code, text }) => `<tr class="gl" data-lo="${safe(code)}"><td></td><th scope="row" title="${safe(text)}">${safe(code)}</th>${e.questions.map((q) => `<td class="l${q.los[code] || 0}">${cell(`lo-${safe(code)}`, q.u, q.los[code] || 0, words.level_of.replace("{question}", q.name).replace("{lo}", code), ' inputmode="numeric"')}</td>`).join("")}<td class="gres">${score(examLo(e, code))}</td><td></td></tr>`).join("");
    const rows = e.rows.map((r) => {
      const total = totalOf(r, e), who = r.name || r.number;
      return `<tr class="gs${r.absent ? " off" : ""}" data-row="${r.u}"><td>${r.in_class ? `<span class="gfix">${safe(r.number || r.key)}</span>` : cell(r.u, "number", r.number, `${words.number}, ${who}`)}</td><th scope="row">${r.in_class ? `<span class="gfix">${safe(who)}</span>` : cell(r.u, "who", r.name, words.name)}</th>${e.questions.map((q) => `<td class="${r.unsure.includes(q.u) ? "unsure" : ""}">${cell(r.u, q.u, r.absent ? "" : r.scores[q.u], words.mark_of.replace("{name}", who).replace("{question}", q.name).replace("{max}", show(q.max)), ` inputmode="decimal"${r.absent ? " disabled" : ""}`)}</td>`).join("")}<td class="gres">${r.absent ? fill("absent") : total === null ? "" : `<b>${one.format(total)}</b>`}</td><td class="gdo">${closed ? "" : `<label class="gaway"><input type="checkbox" data-away="${r.u}"${r.absent ? " checked" : ""} aria-label="${fill("absent_of", { name: who })}"><span>${fill("absent")}</span></label>${bin(`data-bin-r="${r.u}"`, who)}`}</td></tr>`;
    }).join("");
    const means = e.rows.some((r) => has(r, e)) ? `<tr class="gm"><td></td><th scope="row">${fill("class_mean")}</th>${e.questions.map((q) => `<td>${show(Math.round((mean(e.rows.filter((r) => !r.absent && r.scores[q.u] !== null).map((r) => r.scores[q.u])) ?? NaN) * 10) / 10 || "")}</td>`).join("")}<td class="gres">${score(mean(e.rows.filter((r) => has(r, e)).map((r) => totalOf(r, e))))}</td><td></td></tr>` : "";
    const add = closed ? "" : `<tr class="gnew"><td colspan="${n + 4}"><button type="button" class="action" data-do="add-student">${fill("add_student")}</button></td></tr>`;
    return `<table class="gtable"><thead>${head}</thead><tbody>${topic}${points}${los}</tbody><tbody><tr class="gh"><th scope="col">${fill("number")}</th><th scope="col">${fill("name")}</th>${e.questions.map((q) => `<th scope="col">${safe(q.name)}</th>`).join("")}<th scope="col">%</th><td></td></tr>${rows}${means}${add}</tbody></table>`;
  }
  function results() {
    const all = people(), los = sheet.los.map((l) => l.code), classLo = Object.fromEntries(los.map((lo) => [lo, mean(all.map((p) => p.los[lo]))])), classPo = Object.fromEntries(sheet.pos.map(({ code }) => [code, mean(all.map((p) => p.pos[code]))]));
    const matrix = `<table class="gtable gmatrix"><thead><tr><th scope="col">PO</th><th scope="col" class="gwho">${fill("outcome")}</th>${sheet.los.map((l) => `<th scope="col" title="${safe(l.text)}">${safe(l.code)}</th>`).join("")}<th scope="col">${fill("score")}</th></tr></thead><tbody><tr class="gm"><td></td><th scope="row">${fill("class")}</th>${los.map((lo) => `<td class="gres">${score(classLo[lo])}</td>`).join("")}<td></td></tr>${sheet.pos.map((po) => `<tr class="gl"><th scope="row">${safe(po.code)}</th><td class="gtext">${safe(po.name)}</td>${los.map((lo) => { const level = sheet.matrix[po.code]?.[lo] || 0; return `<td class="l${level}">${cell(`po-${safe(po.code)}`, lo, level, words.matrix_of.replace("{po}", po.code).replace("{lo}", lo), ' inputmode="numeric"')}</td>`; }).join("")}<td class="gres">${score(classPo[po.code])}</td></tr>`).join("")}</tbody></table>`;
    const some = all.filter((p) => los.some((lo) => p.los[lo] !== null)), seen = sheet.pos.filter(({ code }) => classPo[code] !== null);
    return `${matrix}${some.length ? `<table class="gtable gall"><thead><tr><th scope="col" class="gwho">${fill("name")}</th>${[...los, ...seen.map((p) => p.code)].map((c) => `<th scope="col">${safe(c)}</th>`).join("")}</tr></thead><tbody>${some.map((p) => `<tr><th scope="row">${safe(p.name)}</th>${los.map((lo) => `<td>${score(p.los[lo])}</td>`).join("")}${seen.map(({ code }) => `<td>${score(p.pos[code])}</td>`).join("")}</tr>`).join("")}</tbody></table>` : ""}`;
  }

  // Ada.
  let display = ["", "plain"];
  const put = (text, tone) => canvas.calculator?.words(String(text).toLocaleUpperCase(lang), tone);
  const act = (name) => canvas.calculator?.act(name);
  function speak({ title = "", lines = [], html = "", buttons = "", show: text = "", tone = "plain" }) {
    bubble.innerHTML = `${title ? `<h2>${title}</h2>` : ""}${lines.map((l) => `<p${title ? "" : ' class="answer"'}>${l}</p>`).join("")}${html}`;
    redraw(next, buttons);
    if (text) { display = [text, tone]; put(...display); }
  }
  // Exams whose questions a new exam can start from: this term's, then the same course in earlier terms.
  const sources = (e) => [...sheet.exams.filter((x) => x !== e && x.questions.length), ...sheet.earlier];
  const tell = (what) => { said = what; advise(); };  // stays until the next change
  function advise() {
    if (said) { speak(said); return; }
    const e = exam();
    if (closed) { const guest = "looking" in root.dataset; speak({ title: fill(guest ? "looking_title" : "closed", { course: root.dataset.course }), lines: [fill(guest ? "looking_line" : "closed_line")], show: root.dataset.course }); return; }
    if (!sheet.exams.length) { speak({ title: fill("no_exam"), lines: [fill("no_exam_line")], buttons: button('data-do="add-exam"', words.add_exam), show: words.exam }); return; }
    if (!e) {
      const some = people().some((p) => Object.values(p.los).some((v) => v !== null));
      speak({ title: fill("results_title"), lines: [fill(some ? "results_line" : "results_none")], show: words.results }); return;
    }
    const go = (r, c, label) => button(`data-go="${safe(r)}|${safe(c)}"`, label), extra = e.apart ? [`${fill("apart", { n: e.apart })} <a href="${safe(e.scan)}">${fill("other_table")}</a>`] : [];
    if (!e.questions.length) { const from = sources(e); speak({ title: fill("no_question"), lines: [fill(from.length ? "copy_line" : "no_question_line"), ...extra], buttons: from.map((s, i) => button(`data-copy="${i}"`, words.copy_from.replace("{exam}", s.name))).join("") + button('data-do="add-question"', words.add_question), show: words.d_question }); return; }
    const nameless = e.rows.filter((r) => !r.name && !r.number && has(r, e));
    if (nameless.length) { speak({ title: fill(nameless.length === 1 ? "whose_one" : "whose", { n: nameless.length }), lines: [fill("whose_line")], buttons: go(nameless[0].u, "who", words.go_there), show: words.name, tone: "low" }); return; }
    const unsure = e.rows.flatMap((r) => r.unsure.map((q) => [r.u, q]));
    if (unsure.length) { speak({ title: fill(unsure.length === 1 ? "unsure_one" : "unsure", { n: unsure.length }), lines: [fill("unsure_line"), ...extra], buttons: go(...unsure[0], words.show_first) + button('data-do="right"', words.right, true), show: words.look, tone: "low" }); return; }
    const loose = e.questions.find((q) => !sheet.los.some((l) => q.los[l.code]));
    if (loose && sheet.los.length) { speak({ title: fill("loose", { question: loose.name }), lines: [fill("loose_line")], buttons: go(`lo-${sheet.los[0].code}`, loose.u, words.go_there), show: loose.name }); return; }
    const sum = e.questions.reduce((a, q) => a + q.max, 0), marked = e.rows.filter((r) => has(r, e));
    if (Math.abs(sum - 100) > 0.001 && !marked.length) { speak({ title: fill("points_sum", { n: show(sum) }), lines: [fill("points_line")], buttons: go("max", e.questions[0].u, words.see_points), show: `${show(sum)} / 100` }); return; }
    if (!e.rows.length) { speak({ title: fill("no_student"), lines: [fill("no_student_line"), ...extra], buttons: button('data-do="add-student"', words.add_student) + ("phone" in root.dataset ? `<a class="action" href="${safe(e.scan)}">${fill("phone")}</a>` : ""), show: `${show(sum)} / 100`, tone: "good" }); return; }
    const gaps = e.rows.filter((r) => !r.absent).flatMap((r) => e.questions.filter((q) => r.scores[q.u] === null).map((q) => [r.u, q.u])).filter(([r]) => e.rows.find((x) => x.u === r).total === null || has(e.rows.find((x) => x.u === r), e));
    if (gaps.length) { speak({ title: fill(gaps.length === 1 ? "left_one" : "left", { n: gaps.length }), lines: [fill("left_line"), ...extra], buttons: go(...gaps[0], words.next_gap), show: gaps.length > 999 ? words.points : `${gaps.length}` }); return; }
    const fresh = marked.filter((r) => r.in_class && (r.total === null || Math.abs(r.total - (r.absent ? 0 : totalOf(r, e))) > 0.011));
    if (fresh.length) { speak({ title: fill("ready", { exam: e.name }), lines: [fill(fresh.length === 1 ? "ready_one" : "ready_line", { n: fresh.length })], buttons: button('data-do="grades"', words.write), show: words.done, tone: "good" }); return; }
    const scores = sheet.los.map((l) => [l.code, examLo(e, l.code)]).filter(([, v]) => v !== null).sort((a, b) => a[1] - b[1]);
    if (scores.length && scores[0][1] < sheet.target) {
      const [lo, value] = scores[0], worst = e.questions.filter((q) => q.los[lo]).map((q) => [q, q.los[lo] * (q.max - (mean(marked.map((r) => got(r, q))) ?? q.max))]).sort((a, b) => b[1] - a[1])[0][0];
      speak({ title: fill("low", { lo, score: one.format(value), exam: e.name }), lines: [fill("low_line", { target: show(sheet.target), question: worst.name }), ...extra], buttons: go("max", worst.u, words.see_question) + button('data-tab="0"', words.see_results), show: `${lo} ${one.format(value)}`, tone: "low" }); return;
    }
    if (scores.length) { speak({ title: fill("all_good"), lines: [fill("all_good_line"), ...extra], buttons: button('data-tab="0"', words.see_results), show: words.good, tone: "good" }); return; }
    const empty = sheet.los.find((l) => !measured(e, l.code));
    speak(empty ? { title: fill("empty_lo", { lo: empty.code }), lines: [fill("empty_lo_line")], buttons: go(`lo-${empty.code}`, e.questions[0].u, words.go_there), show: empty.code } : { title: fill("no_student"), lines: [fill("no_student_line")], buttons: button('data-do="add-student"', words.add_student), show: e.name });
  }

  // Saving: what differs from the server's copy goes, one request at a time.
  let busy = false, waiting = false, failed = false;
  async function send(url, body) {
    const isForm = body instanceof FormData, headers = { Accept: "application/json", "X-CSRFToken": form.elements.csrfmiddlewaretoken.value, ...(isForm ? {} : { "Content-Type": "application/json" }) };
    return fetch(url, { method: "POST", headers, body: isForm ? body : JSON.stringify(body) }).then((r) => (r.headers.get("content-type")?.includes("json") ? r.json() : { problem: words.not_saved, lost: true })).catch(() => ({ problem: words.offline, lost: true }));
  }
  function changes(now, was) {
    const body = { do: "exam", exam: now.id, base: was.base }, names = was.questions.map((q) => q.u);
    for (const key of ["name", "percent", "held"]) if (now[key] !== was[key]) body[key] = now[key];
    const bare = (e) => JSON.stringify(e.questions.map(({ name, topic, max, los, u }) => [u, name, topic, max, Object.entries(los).filter(([, v]) => v).sort()]));
    if (bare(now) !== bare(was)) body.questions = now.questions.map((q) => ({ name: q.name, topic: q.topic, max: q.max, los: q.los, from: names.includes(q.u) ? names.indexOf(q.u) : null }));
    const before = new Map(was.rows.map((r) => [r.u, r]));
    body.rows = now.rows.filter((r) => r.name || r.number || r.in_class).filter((r) => {
      const old = before.get(r.u);
      return !old || old.name !== r.name || old.number !== r.number || old.absent !== r.absent || r.unsure.length !== old.unsure.length || now.questions.some((q) => (old.scores[q.u] ?? null) !== r.scores[q.u]);
    }).map((r) => { const old = before.get(r.u); return { key: old && (old.id || r.in_class) ? old.key : "", number: r.in_class ? r.key : r.number, name: r.name, seen: old ? was.questions.map((q) => old.scores[q.u] ?? null) : null, was_absent: Boolean(old?.absent), absent: r.absent, scores: now.questions.map((q) => r.scores[q.u]), checked: old ? now.questions.map((q, i) => (old.unsure.includes(q.u) && !r.unsure.includes(q.u) ? i : -1)).filter((i) => i >= 0) : [] }; });
    const there = new Set(now.rows.map((r) => r.u));
    body.gone = was.rows.filter((r) => r.id && !there.has(r.u)).map((r) => r.id);
    return Object.keys(body).length > 5 || body.rows.length || body.gone.length ? body : null;
  }
  async function save() {
    if (busy) { waiting = true; return; }
    const todo = sheet.exams.map((e) => [e, changes(e, kept.get(e.id))]).find(([, body]) => body);
    if (!todo) { status.textContent = failed ? status.textContent : status.textContent && words.saved; return; }
    busy = true;
    status.textContent = words.saving;
    const [target, body] = todo, sent = copyOf(target), answer = await send(root.dataset.save, body);
    busy = false;
    if (answer.problem) {
      failed = true;
      status.textContent = words.not_saved;
      tell({ title: fill("range_title"), lines: [safe(answer.problem)], buttons: button('data-do="again"', words.again) + button('data-do="reload"', words.open_again, true), show: words.oops, tone: "low" });
      return;
    }
    failed = false;
    settle(sent, answer.sheet.exams.find((e) => e.id === sent.id));
    if (waiting) { waiting = false; save(); return; }
    status.textContent = words.saved;
    if (sheet.exams.some((e) => changes(e, kept.get(e.id)))) save();
  }
  // The server's copy, with the page's own keys on it; what was typed meanwhile stays.
  function settle(sent, found) {
    const rowKeys = new Map(sent.rows.map((r) => [r.in_class ? r.key : r.number || r.name, r.u]));
    const fresh = own(found, { questions: sent.questions, rows: [] });
    fresh.rows = fresh.rows.map((r) => ({ ...r, u: rowKeys.get(r.key) ?? r.u }));
    kept.set(sent.id, copyOf(fresh));
    const now = sheet.exams.find((e) => e.id === sent.id);
    now.base = fresh.base; now.weights = fresh.weights; now.apart = fresh.apart;
    const byKey = new Map(fresh.rows.map((r) => [r.u, r]));
    // Marks that came from somewhere else meanwhile: a cell nobody touched here since takes them.
    const mine = new Map(sent.rows.map((r) => [r.u, r])), same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    let came = false;
    const here = new Set(fresh.rows.map((r) => r.id)), known = new Set(sent.rows.map((r) => r.id).filter(Boolean));
    now.rows = now.rows.filter((r) => { const gone = r.id && (r.name || r.number) && mine.get(r.u)?.id && !here.has(r.id) && !byKey.has(r.u) && same(r, mine.get(r.u)); came = came || gone; return !gone; });
    for (const r of now.rows) {
      const f = byKey.get(r.u), s = mine.get(r.u);
      if (!f) continue;
      r.id = f.id; r.key = f.key; r.total = f.total;
      if (!s) continue;
      for (const q of now.questions) if (q.u in f.scores && r.scores[q.u] === s.scores[q.u] && r.scores[q.u] !== f.scores[q.u]) { r.scores[q.u] = f.scores[q.u]; came = true; }
      if (r.absent === s.absent && r.absent !== f.absent) { r.absent = f.absent; came = true; }
      if (same(r.unsure, s.unsure)) r.unsure = [...f.unsure];
    }
    for (const f of fresh.rows) if (!mine.has(f.u) && !(f.id && known.has(f.id)) && !now.rows.some((r) => r.u === f.u)) { now.rows.push(copyOf(f)); came = true; }
    if (!came) return;
    history = []; future = [];
    const typing = document.activeElement?.closest?.(".g");
    if (!typing || typing.value === typing.defaultValue) draw();
  }

  // Changes with undo. A step is the exam as it was before.
  function change(then, { quiet = false, step = true } = {}) {
    const e = exam(), before = copyOf(e);
    then(e);
    if (step) { history.push([e.id, before]); history = history.slice(-60); future = []; }
    if (!quiet) said = null;
    draw(); advise(); save();
  }
  function back(from, to, title) {
    const step = from.pop();
    if (!step) return;
    const [id, before] = step, now = sheet.exams.find((e) => e.id === id);
    if (!now) return;
    to.push([id, copyOf(now)]);
    const ids = new Map(now.rows.map((r) => [r.u, r]));
    Object.assign(now, copyOf(before), { base: now.base, weights: now.weights });
    for (const r of now.rows) { const live = ids.get(r.u); r.id = live ? live.id : 0; if (live) { r.total = live.total; r.key = live.key; } }
    open = id;
    tell({ title: fill(title), lines: [fill("undone_line")], buttons: button('data-do="home"', words.next_step), show: words.done, tone: "good" });
    draw(); save();
  }

  // One typed value into the sheet; the problem it has, or "".
  function set(e, r, c, text) {
    if (r === "name") { const t = text.trim(); if (!t || e.questions.some((q) => q.u !== c && q.name.toLocaleLowerCase(lang) === t.toLocaleLowerCase(lang))) return words.oops; e.questions.find((q) => q.u === c).name = t.slice(0, 40); return ""; }
    if (r === "topic") { e.questions.find((q) => q.u === c).topic = text.trim().replace(/\s+/g, " ").slice(0, 150); return ""; }
    const value = read(text);
    if (r === "max") { if (!(value > 0 && value <= 1000)) return words.points_range; e.questions.find((q) => q.u === c).max = value; return ""; }
    if (r.startsWith("lo-")) { if (value !== null && !(Number.isInteger(value) && value >= 0 && value <= 5)) return words.level_range; e.questions.find((q) => q.u === c).los[r.slice(3)] = value || 0; return ""; }
    const row = e.rows.find((x) => x.u === r);
    if (c === "number") { row.number = text.trim().slice(0, 150); return ""; }
    if (c === "who") { row.name = text.trim().replace(/\s+/g, " ").slice(0, 150); return ""; }
    const q = e.questions.find((x) => x.u === c);
    if (value !== null && !(value >= 0 && value <= q.max)) return words.range.replace("{max}", show(q.max));
    row.scores[c] = value; row.absent = false; row.unsure = row.unsure.filter((u) => u !== c);
    return "";
  }
  function wrong(input, text) { bad = [input.dataset.r, input.dataset.c]; input.setAttribute("aria-invalid", "true"); tell({ title: fill("range_title"), lines: [safe(text)], show: words.oops, tone: "low" }); }
  function commit(input) {
    const { r, c } = input.dataset, text = input.value;
    if (r.startsWith("po-")) { level(r.slice(3), c, input); return; }
    const e = exam(), before = JSON.stringify([e.questions, e.rows]), trial = copyOf(e), problem = set(trial, r, c, text);
    if (problem) { wrong(input, problem); return; }
    bad = null;
    if (JSON.stringify([trial.questions, trial.rows]) === before) { input.removeAttribute("aria-invalid"); if (said?.tone === "low") tell(null); return; }
    change((now) => set(now, r, c, text));
  }
  async function level(po, lo, input) {
    const value = read(input.value) ?? 0;
    if (!(Number.isInteger(value) && value >= 0 && value <= 5)) { wrong(input, words.level_range); return; }
    if ((sheet.matrix[po]?.[lo] || 0) === value) return;
    (sheet.matrix[po] ||= {})[lo] = value;
    said = null;
    draw(); advise();
    status.textContent = words.saving;
    const answer = await send(root.dataset.save, { do: "levels", levels: { [po]: { [lo]: value } } });
    status.textContent = answer.problem ? words.not_saved : words.saved;
    if (answer.problem) tell({ lines: [safe(answer.problem)], buttons: button('data-do="reload"', words.open_again), show: words.oops });
  }

  // Moving about, like in a sheet.
  const order = () => [...new Set([...panel.querySelectorAll(".g")].map((i) => i.dataset.r))];
  const across = (r) => [...panel.querySelectorAll(`.g[data-r="${CSS.escape(r)}"]`)].map((i) => i.dataset.c);
  const at = (r, c) => panel.querySelector(`.g[data-r="${CSS.escape(r)}"][data-c="${CSS.escape(c)}"]`);
  function step(input, down, right) {
    const { r, c } = input.dataset;
    if (right) { const row = across(r), i = row.indexOf(c) + right; if (row[i]) focus(r, row[i]); return; }
    const rows = order();
    for (let i = rows.indexOf(r) + down; rows[i]; i += down) if (at(rows[i], c) && !at(rows[i], c).disabled) { focus(rows[i], c); return; }
  }
  function focus(r, c) { const input = at(r, c); if (!input) return; input.focus({ preventScroll: true }); input.scrollIntoView({ block: "nearest", inline: "nearest" }); input.select?.(); }
  panel.addEventListener("keydown", (event) => {
    const input = event.target.closest(".g");
    if (!input) return;
    const { r, c } = input.dataset, ends = input.selectionStart === 0 && input.selectionEnd === input.value.length, edge = (n) => ends || (input.selectionStart === input.selectionEnd && input.selectionStart === (n < 0 ? 0 : input.value.length));
    const go = (down, right) => { event.preventDefault(); step(input, down, right); };
    if (event.key === "Enter" && !(input.tagName === "TEXTAREA" && event.shiftKey)) {
      const e = exam(), row = e?.rows.find((x) => x.u === r);
      if (row?.unsure.includes(c) && read(input.value) === row.scores[c] && row.scores[c] !== null) change(() => { row.unsure = row.unsure.filter((u) => u !== c); }, { step: false });
      go(event.shiftKey ? -1 : 1, 0);
      if (document.activeElement === input && input.value !== input.defaultValue) commit(input);  // the last row: nowhere to go, the mark still counts
    } else if (event.key === "ArrowDown" && input.tagName !== "TEXTAREA") go(1, 0);
    else if (event.key === "ArrowUp" && input.tagName !== "TEXTAREA") go(-1, 0);
    else if (event.key === "ArrowRight" && edge(1)) go(0, 1);
    else if (event.key === "ArrowLeft" && edge(-1)) go(0, -1);
    else if (event.key === "Escape") { draw(); at(r, c)?.focus(); at(r, c)?.select(); bad = null; tell(null); }
  });
  root.addEventListener("keydown", (event) => {
    if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== "z" || closed) return;
    const input = event.target.closest(".g");
    if (input && input.value !== input.defaultValue) return;  // still typing: the box undoes itself
    event.preventDefault();
    if (event.shiftKey) back(future, history, "undone"); else back(history, future, "undone");
  });
  panel.addEventListener("focusin", (event) => { if (event.target.matches("input.g")) event.target.select(); });
  panel.addEventListener("change", (event) => {
    const input = event.target;
    if (input.dataset.away) change((e) => { const r = e.rows.find((x) => x.u === input.dataset.away); r.absent = input.checked; if (r.absent) { r.unsure = []; for (const q of e.questions) r.scores[q.u] = null; } });
    else if (input.matches(".g")) commit(input);
  });
  // A block from Excel or Google Sheets fills cells to the right and down; more names than rows make new rows.
  panel.addEventListener("paste", (event) => {
    const input = event.target.closest(".g"), text = event.clipboardData.getData("text/plain").replace(/\r/g, "").replace(/\n$/, "");
    if (closed || !input || !/[\t\n]/.test(text) || !open || input.dataset.r === "topic") return;
    event.preventDefault();
    const block = text.split("\n").map((line) => line.split("\t")), e = exam(), trial = copyOf(e), cols = ["number", "who", ...trial.questions.map((q) => q.u)], from = cols.indexOf(input.dataset.c), fixed = ["name", "topic", "max", ...sheet.los.map((l) => `lo-${l.code}`)];
    let rows = [...fixed, ...trial.rows.map((r) => r.u)], start = rows.indexOf(input.dataset.r), n = 0, problem = "";
    if (start >= fixed.length) while (rows.length < start + block.length) { const row = blank(trial); trial.rows.push(row); rows = [...rows, row.u]; }
    block.forEach((line, i) => line.forEach((value, j) => {
      const r = rows[start + i], c = cols[from + j], row = trial.rows.find((x) => x.u === r);
      if (!r || !c || problem || (row?.in_class && (c === "number" || c === "who")) || (start < fixed.length && !row && start + i >= fixed.length)) return;
      if (["name", "topic", "max"].includes(r) || r.startsWith("lo-")) { if (c === "number" || c === "who") return; }
      const why = set(trial, r, c, value);
      if (why) problem = `${row ? safe(row.name || row.number) : safe(r)}: ${why}`; else n += 1;
    }));
    if (problem) { tell({ title: fill("range_title"), lines: [problem], show: words.oops, tone: "low" }); return; }
    said = { title: fill("pasted", { n }), buttons: button('data-do="undo"', words.undo), show: words.done, tone: "good" };
    if (trial.rows.some((r) => !r.name && !r.number && has(r, trial))) said = null;  // Ada asks whose they are
    change((now) => { now.questions = trial.questions; now.rows = trial.rows; }, { quiet: true });
  });
  const blank = (e) => ({ id: 0, u: `r${uid += 1}`, number: "", key: "", name: "", in_class: false, absent: false, unsure: [], total: null, scores: Object.fromEntries(e.questions.map((q) => [q.u, null])) });

  bar.addEventListener("change", (event) => {
    const { of } = event.target.dataset, value = event.target.value.trim();
    if (!of) return;
    if (of === "percent") { const n = read(value); if (n !== null && !(n >= 0 && n <= 100)) { tell({ title: fill("range_title"), lines: [fill("share_range")], show: words.oops, tone: "low" }); return; } change((e) => { e.percent = n; }); }
    else if (of !== "name" || value) change((e) => { e[of] = value; });
  });

  // The form as Excel.
  let brought = null;
  function choose() {
    const input = document.createElement("input");
    input.type = "file"; input.accept = ".xlsx";
    input.addEventListener("change", () => { if (input.files[0]) look(input.files[0]); });
    input.click();
  }
  async function look(file) {
    brought = file;
    tell({ html: `<p class="thinking">${fill("looking")}</p>`, show: words.hmm });
    act("signs");
    root.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
    const body = new FormData();
    body.append("file", file);
    const found = await send(root.dataset.upload, body);
    act("");
    if (found.problem) { tell({ lines: [safe(found.problem)], buttons: button('data-do="home"', words.back, true), show: words.oops }); return; }
    const lines = found.exams.flatMap((e) => [
      fill(e.marked ? "form_exam" : "form_blank", { exam: e.name, q: e.questions, s: e.marked }), ...(e.new ? [fill("form_new", { exam: e.name })] : []), ...(e.had && e.marked ? [fill("form_replaces", { n: e.had, exam: e.name })] : []),
      ...(e.over ? [fill("form_over", { n: e.over })] : []), ...(e.loose.length ? [fill("form_loose", { question: e.loose.join(", ") })] : []), ...(e.unknown.length ? [fill("form_unknown", { lo: e.unknown.join(", ") })] : []),
    ]).concat(found.beside ? [fill("form_beside", { n: found.beside })] : []);
    tell({ title: fill(found.exams.length === 1 ? "form_one" : "form_title", { n: found.exams.length }), lines, buttons: button('data-do="bring"', words.form_put.replace("{course}", root.dataset.course)) + button('data-do="home"', words.leave, true), show: words.done });
    act("found");
    next.querySelector("button").focus({ preventScroll: true });
  }
  async function bring() {
    const body = new FormData();
    body.append("file", brought);
    body.append("sure", "1");
    tell({ html: `<p class="thinking">${fill("saving")}</p>`, show: words.saving });
    const answer = await send(root.dataset.upload, body);
    if (answer.problem) { tell({ lines: [safe(answer.problem)], buttons: button('data-do="home"', words.back, true), show: words.oops }); return; }
    history = []; future = [];
    take(answer.sheet);
    open = answer.done.first;
    tell({ title: fill("form_done"), lines: [...(answer.done.students ? [fill("form_done_line", { n: answer.done.students })] : []), ...(answer.done.over ? [fill("form_over", { n: answer.done.over })] : []), ...(answer.done.hidden ? [fill("form_hidden")] : [])], buttons: button('data-do="home"', words.show_first) + button('data-do="take-back"', words.take_back, true), show: words.done, tone: "good" });
    act("found");
    draw();
  }
  async function simple(body, then) {
    const answer = await send(root.dataset.save, body);
    if (answer.problem) { tell({ lines: [safe(answer.problem)], buttons: button('data-do="home"', words.back, true), show: words.oops }); return; }
    take(answer.sheet);
    if (!exam()) open = sheet.exams[0]?.id ?? 0;
    then(answer);
    draw(); advise();
  }

  const DO = {
    undo: () => back(history, future, "undone"), redo: () => back(future, history, "undone"), upload: choose, bring, again: () => { failed = false; said = null; save(); advise(); }, reload: () => location.reload(), home: () => tell(null),
    "take-back": () => simple({ do: "undo" }, () => { said = { title: fill("taken_back"), show: words.done, tone: "good" }; }),
    "add-exam": () => { const names = new Set(sheet.exams.map((e) => e.name.toLowerCase())); let n = sheet.exams.length + 1; while (names.has(`${words.exam} ${n}`.toLowerCase())) n += 1; simple({ do: "add", name: `${words.exam} ${n}` }, (a) => { open = a.added; said = null; setTimeout(() => { const i = bar.querySelector(".gname"); i.focus(); i.select(); }); }); },
    delete: () => simple({ do: "delete", exam: open }, () => { said = null; history = []; future = []; }),
    grades: () => simple({ do: "grades", exam: open }, (a) => { said = { title: fill(a.changed === 1 ? "written_one" : "written", { n: a.changed }), buttons: button('data-do="home"', words.back, true), show: words.done, tone: "good" }; act("found"); }),
    right: () => change((e) => { for (const r of e.rows) r.unsure = r.unsure.filter((u) => r.scores[u] === null); }),
    "add-question": () => { let u; change((e) => { let n = e.questions.length + 1; while (e.questions.some((q) => q.name === `${words.question} ${n}`)) n += 1; const sum = e.questions.reduce((a, q) => a + q.max, 0); u = `q${uid += 1}`; e.questions.push({ u, name: `${words.question} ${n}`, topic: "", max: sum > 0 && sum < 100 ? Math.min(100 - sum, 20) : 20, los: {} }); for (const r of e.rows) r.scores[u] = null; }); focus("name", u); },
    "add-student": () => { let u; change((e) => { const row = blank(e); u = row.u; e.rows.push(row); }); focus(u, "who"); },
    google: () => {
      const e = exam() || sheet.exams.find((x) => x.rows.length) || sheet.exams[0];
      if (!e?.questions.length) { tell(null); return; }
      window.googleSheet(root.dataset.workbook.replace("/0/", `/${e.id}/`));
    },
  };
  root.addEventListener("click", (event) => {
    const b = event.target.closest("button");
    if (!b || b.type === "submit" || b.disabled) return;
    const d = b.dataset;
    if (d.do) DO[d.do]();
    else if (d.tab !== undefined) { open = Number(d.tab); said = null; draw(); advise(); if (tabs.contains(b)) tabs.querySelector('[aria-selected="true"]').focus(); }
    else if (d.go) { const [r, c] = d.go.split("|"); focus(r, c); at(r, c)?.scrollIntoView({ block: "center", inline: "center", behavior: calm ? "auto" : "smooth" }); }
    else if (d.copy) {
      const from = sources(exam())[Number(d.copy)], codes = sheet.los.map((l) => l.code);
      said = { title: fill("copied_from", { exam: from.name }), lines: [fill("copied_from_line")], buttons: button('data-do="home"', words.next_step) + button('data-do="undo"', words.undo, true), show: words.done, tone: "good" };
      change((e) => {
        e.questions = from.questions.map((q) => ({ u: `q${uid += 1}`, name: q.name, topic: q.topic || "", max: q.max, los: Object.fromEntries(Object.entries(q.los || {}).filter(([lo]) => codes.includes(lo))) }));
        for (const r of e.rows) { r.unsure = []; for (const q of e.questions) r.scores[q.u] = null; }
      }, { quiet: true });
      act("found");
    }
    else if (d.binQ || d.binR) {
      const e = exam(), q = e.questions.find((x) => x.u === d.binQ), r = e.rows.find((x) => x.u === d.binR), what = q ? q.name : r.name || r.number;
      said = what && (q || has(r, e)) ? { title: fill("removed", { what }), lines: [fill("removed_line")], buttons: button('data-do="undo"', words.undo), show: words.done } : null;
      change((now) => {
        if (q) { now.questions = now.questions.filter((x) => x.u !== q.u); for (const row of now.rows) { delete row.scores[q.u]; row.unsure = row.unsure.filter((u) => u !== q.u); } }
        else if (r.in_class) { const row = now.rows.find((x) => x.u === r.u); row.absent = false; row.unsure = []; for (const x of now.questions) row.scores[x.u] = null; }
        else now.rows = now.rows.filter((x) => x.u !== r.u);
      }, { quiet: true });
    }
  });
  tabs.addEventListener("keydown", (event) => {
    const move = { ArrowRight: 1, ArrowLeft: -1 }[event.key], all = [...tabs.children], i = all.indexOf(event.target);
    if (move && i >= 0) { event.preventDefault(); all[(i + move + all.length) % all.length].click(); }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = field.value.trim();
    if (!question) return;
    field.value = "";
    tell({ html: `<p class="thinking">${fill("thinking")}</p>`, show: words.hmm });
    act("signs");
    const body = new FormData();
    body.append("question", `${root.dataset.course}: ${question}`);
    body.append("history", JSON.stringify(talkHistory));
    body.append("at", location.pathname);
    const answer = await send(root.dataset.ask, body);
    act("");
    if (answer.text) { talkHistory = [...talkHistory, [question, answer.text]].slice(-4); window.ada.remember(talkHistory); window.ada.draft(answer.message, form); }
    tell({ lines: [answer.text ? safe(answer.text) : fill("no_claude")], buttons: `${(answer.changes || []).filter((c) => c.do === "open").map((c) => `<a class="action" href="${safe(c.url)}">${safe(c.label)}</a>`).join("")}${button('data-do="home"', words.back, true)}`, show: answer.says || words.done });
  });

  // Papers from the phone come in while the page is open.
  setInterval(async () => {
    if (document.hidden || busy || bad || !sheet.exams.some((e) => e.live) || sheet.exams.some((e) => changes(e, kept.get(e.id)))) return;
    const typing = document.activeElement?.closest?.(".g");
    if (typing && typing.value !== typing.defaultValue) return;
    const found = await fetch(`${location.pathname}?json`, { headers: { Accept: "application/json" } }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (!found || busy || sheet.exams.some((e) => changes(e, kept.get(e.id)))) return;
    const count = (s) => s.exams.reduce((a, e) => a + e.rows.filter((r) => r.id).length + e.apart, 0), more = count(found) - count(sheet);
    if (more <= 0) return;
    take(found);
    history = []; future = [];
    draw();
    tell({ title: fill(more === 1 ? "papers_one" : "papers", { n: more }), lines: [fill("papers_line")], buttons: button('data-do="home"', words.show_first), show: words.look, tone: "good" });
    act("found");
  }, 5000);
  addEventListener("beforeunload", (event) => { if (busy || sheet.exams.some((e) => e.rows.some((r) => !r.name && !r.number && has(r, e))) || sheet.exams.some((e) => changes(e, kept.get(e.id)))) event.preventDefault(); });

  take(JSON.parse(document.getElementById("sheet-data").textContent));
  const wanted = Number(new URLSearchParams(location.search).get("exam"));
  open = (sheet.exams.find((e) => e.id === wanted) || sheet.exams.find((e) => e.rows.some((r) => r.id)) || sheet.exams.find((e) => e.questions.length) || sheet.exams[0])?.id ?? 0;
  canvas.addEventListener("ready", () => { put(...display); act("invite"); }, { once: true });
  draw(); advise();
})();
