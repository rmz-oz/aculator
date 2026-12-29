// The ring of skills: the calculator tells it in five steps, a grade can be moved to see
// what it does, and a question can be asked at any time. Suggested questions are answered
// here; typed ones go to the server (assistant.py) and are answered here when it cannot.
"use strict";
(() => {
  const box = document.querySelector(".skills");
  if (!box) return;
  const data = JSON.parse(document.getElementById("skills-data").textContent), words = JSON.parse(document.getElementById("skills-words").textContent);
  const $ = (selector) => box.querySelector(selector), canvas = $(".skills-talk canvas"), inside = $(".inside"), form = $(".skills-ask"), field = form.elements.question;
  const mine = data.who === "student", target = data.target, lang = document.documentElement.lang;
  const one = new Intl.NumberFormat(lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 }), whole = new Intl.NumberFormat(lang, { maximumFractionDigits: 0 });
  const safe = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const fill = (key, values = {}) => safe(words[key]).replace(/\{(\w+)\}/g, (_, name) => safe({ target: whole.format(target), term: data.term, ...values }[name]));
  const round = (value) => Math.round(value * 10 + 1e-6) / 10;

  const measured = data.pos.filter((po) => po.score !== null), find = (code) => data.pos.find((po) => po.code === code);
  const low = (po) => po.score !== null && po.score < target, byScore = [...measured].sort((a, b) => a.exact - b.exact);
  const weak = byScore[0], best = byScore.at(-1), lows = byScore.filter(low);
  // The part that takes most from a skill, and the grade in it that would have been enough.
  const pull = (po) => po.parts.map((part) => ({ part, points: part.share * (po.exact - part.score) })).sort((a, b) => b.points - a.points)[0];
  function enough(po) {
    const { part } = pull(po), needed = Math.ceil(part.score + (target - po.exact) / part.share), to = needed > part.score && needed <= 100 ? needed : Math.min(100, Math.round(part.score + 10));
    return { part, to, value: round(po.exact + (to - part.score) * part.share) };
  }
  const moved = {};
  const value = (po) => (po.score === null ? null : Object.keys(moved).length ? round(po.exact + po.parts.reduce((sum, part) => sum + ((moved[part.id] ?? part.score) - part.score) * part.share, 0)) : po.score);

  const STEPS = [
    () => ({ lit: measured, title: fill("title"), text: [fill("sum", { best: best.name, high: one.format(best.score) }), fill("sum_weak", { weak: weak.name, low: one.format(weak.score) }), lows.length ? fill("count", { low: lows.length, all: measured.length }) : ""].filter(Boolean), show: fill("ask_me") }),
    () => { const part = [...best.parts].sort((a, b) => b.share * b.score - a.share * a.score)[0]; return { po: best, title: fill("best", { name: best.name }), text: [fill("best_text", { part: part.name, score: one.format(part.score) })] }; },
    () => ({ po: weak, title: fill("weak", { name: weak.name }), text: standing(weak) }),
    () => ({ po: weak, title: fill("why"), text: [why(weak)] }),
    () => { const { part, to, value: then } = enough(weak); return { po: weak, title: fill("what"), number: then, text: [fill("what_text", { part: part.name, to, score: one.format(part.score), name: weak.name, value: one.format(then) })] }; },
  ];
  function standing(po) {
    const lines = [low(po) ? fill("gap", { gap: one.format(target - po.score) }) : fill("met")];
    if (!mine) lines.push(fill("below", po));
    return lines;
  }
  function why(po) {
    const { part, points } = pull(po), lowest = [...po.parts].sort((a, b) => a.score - b.score)[0];
    return points < 0.5 ? fill("why_even", { part: lowest.name, score: one.format(lowest.score) }) : fill("why_text", { part: part.name, score: one.format(part.score), name: po.name });
  }
  const about = (po) => (po.score === null ? { po, title: safe(po.name), text: [fill(po.thin ? "thin" : "none")] }
    : { po, title: safe(po.name), text: [...standing(po), low(po) ? why(po) : "", mine && po.department !== null ? fill("department", { department: one.format(po.department) }) : ""].filter(Boolean) });

  // Questions the page can answer without help.
  const LETTERS = { ı: "i", ş: "s", ğ: "g", ü: "u", ö: "o", ç: "c", â: "a" };
  const flat = (text) => text.toLocaleLowerCase("tr").replace(/[ışğüöçâ]/g, (c) => LETTERS[c]).replace(/[^a-z0-9 ]/g, " ");
  function reply(question) {
    const asked = flat(question), typed = asked.split(" ").filter((word) => word.length > 3).map((word) => word.slice(0, 5));
    const code = asked.match(/\bpo ?(\d+)\b/), named = (code && find(`PO${code[1]}`)) || data.pos.find((po) => { const own = flat(po.name).split(" ").filter((word) => word.length > 3); return own.length && own.every((word) => typed.includes(word.slice(0, 5))); });
    const po = named || (view.po?.score != null ? view.po : weak);
    if (/kac|how many/.test(asked)) return { lit: lows, title: lows.length ? fill("count", { low: lows.length, all: measured.length }) : fill("all_met"), text: [lows.map((item) => `${safe(item.name)} ${one.format(item.score)}`).join(", ")].filter(Boolean), show: String(lows.length) };
    if (/neden|nicin|niye|why/.test(asked) && po.score !== null) return { po, title: safe(po.name), text: [why(po)] };
    if (named) return about(named);
    if (/zayif|dusuk|kotu|weak|low/.test(asked)) return STEPS[2]();
    if (/guclu|iyi|yuksek|best|strong|high/.test(asked)) return STEPS[1]();
    if (/ne yap|yuksel|calis|improve|should|study/.test(asked)) return STEPS[4]();
    return null;
  }

  // Drawing.
  const TAU = Math.PI * 2, at = (a, r) => [Math.sin(a) * r, -Math.cos(a) * r].map((n) => n.toFixed(1));
  const wedge = (a, b, r, R) => `M${at(a, r)}L${at(a, R)}A${R} ${R} 0 0 1 ${at(b, R)}L${at(b, r)}A${r} ${r} 0 0 0 ${at(a, r)}Z`;
  const state = (po, lit) => [value(po) !== null && value(po) < target && "low", po.score === null && "none", lit && (lit.includes(po) ? "lit" : "dim")].filter(Boolean).join(" ");
  const spoken = (po) => (po.score === null ? `${safe(po.code)} ${safe(po.name)}, ${fill(po.thin ? "thin" : "none")}` : `${safe(po.code)} ${one.format(value(po))} ${safe(po.name)}`);  // in the order it is seen
  function ring(lit) {
    const n = data.pos.length;
    return `<svg viewBox="-520 -345 1040 690" role="group" aria-label="${fill("ring")}">${data.pos.map((po, i) => {
      const middle = (i / n) * TAU, a = middle - TAU / n / 2 + 0.014, b = middle + TAU / n / 2 - 0.014, [x, y] = at(middle, 199), [lx, ly] = at(middle, 322).map(Number), score = value(po);
      const side = Math.abs(lx) < 20 ? "middle" : lx > 0 ? "start" : "end";
      return `<g role="button" tabindex="0" class="${state(po, lit)}" data-po="${safe(po.code)}" aria-label="${spoken(po)}"><path class="track" d="${wedge(a, b, 162, 302)}"/>${score === null ? "" : `<path class="fill" d="${wedge(a, b, 162, 162 + 1.4 * Math.max(4, Math.min(100, score)))}"/>`}<text class="in" x="${x}" y="${y - (score === null ? 0 : 14)}">${safe(po.code)}</text> ${score === null ? "" : `<text class="in number" x="${x}" y="${Number(y) + 9}">${one.format(score)}</text> `}<text class="name" text-anchor="${side}" x="${lx}" y="${ly}">${safe(po.name)}</text></g>`;
    }).join("")}</svg>`;
  }
  const pad = (lit) => data.pos.map((po) => `<button type="button" class="${state(po, lit)}" data-po="${safe(po.code)}"><b>${safe(po.name)}</b><span>${po.score === null ? fill(po.thin ? "thin" : "none") : one.format(value(po))}</span></button>`).join("");

  let step = 0, view = STEPS[0](), moving = false, turn = 0;
  const calculator = () => canvas.calculator;
  // The little one in the middle of the ring shows the score of what is chosen, else asks to choose.
  function count(number) {
    if (number == null) inside.calculator?.words(words.pick.toLocaleUpperCase(lang));
    else inside.calculator?.type({ label: view.po.code, text: one.format(number), tone: number < target ? "low" : "good" });
  }
  function type() {
    const po = view.po, number = moving && po ? value(po) : view.number ?? po?.score;
    count(number);
    if (view.show || number == null) { calculator()?.words((view.show || words.hmm).toLocaleUpperCase(lang)); return; }
    const show = { label: po.code, text: one.format(number), tone: number < target ? "low" : "good" };
    calculator()?.type(show);
  }
  function draw({ speak = true, focus = "" } = {}) {
    const { po } = view, lit = view.lit || (po ? [po] : null), number = view.said ? null : moving && po ? value(po) : view.number ?? po?.score;
    $(".bubble").innerHTML = view.thinking ? `<p class="thinking">${fill("thinking")}</p>`
      : `${view.title ? `<h2>${view.title}</h2>` : ""}${number == null ? "" : `<p class="number ${number < target ? "low" : ""}">${one.format(number)}</p>`}${(moving ? [fill("slide")] : view.text).map((line) => `<p${view.title ? "" : ' class="answer"'}>${line}</p>`).join("")}`;
    $(".skills-ring").innerHTML = ring(moving ? null : lit);
    $(".skills-pad").innerHTML = pad(moving ? null : lit);
    const slider = $(".skills-move");
    slider.hidden = !moving;
    if (moving && speak) slider.innerHTML = [...po.parts].sort((a, b) => b.share - a.share).slice(0, 5).map((part) => `<label><span>${safe(part.name)}<b>${one.format(moved[part.id] ?? part.score)}</b></span><input type="range" min="0" max="100" step="1" value="${moved[part.id] ?? part.score}" data-part="${safe(part.id)}"></label>`).join("");
    const link = po && po.score !== null && !view.thinking ? (mine ? po.url : pull(po).part.url) : "";
    $(".skills-next").innerHTML = view.thinking ? "" : moving ? `<button type="button" class="action" data-do="real">${fill("real")}</button>`
      : `${step === null ? "" : `<button type="button" class="action arrow" data-do="next">${$(".skills-arrow").innerHTML}${fill(step < STEPS.length - 1 ? "next" : "again")}</button>`}${(po || weak).score === null ? "" : `<button type="button" class="action" data-do="whatif">${fill("whatif")}</button>`}${link ? `<a class="action" href="${safe(link)}">${fill(mine ? "computed" : "report")}</a>` : ""}`;
    $(".skills-hints").innerHTML = moving ? "" : window.hints(words.hints, ["target", "ask", "sums"]);
    if (speak && !view.thinking) type();
    if (focus) [...box.querySelectorAll(focus)].find((el) => el.getClientRects().length)?.focus({ preventScroll: true });
  }
  // On a phone the skills are below the words: go back up to what is said.
  const look = () => { if (matchMedia("(max-width: 1000px)").matches) canvas.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); };
  function show(next, options) { turn += 1; view = next; moving = false; for (const id of Object.keys(moved)) delete moved[id]; draw(options); }

  function pick(code) {
    if (moving && find(code).score !== null) { view = about(find(code)); draw({ focus: `[data-po="${code}"]` }); return; }
    step = null;
    show(about(find(code)), { focus: `[data-po="${code}"]` });
    look();
  }
  box.addEventListener("click", (event) => {
    const button = event.target.closest("[data-po], [data-do], [data-hint]");
    if (!button) return;
    const { po, hint } = button.dataset;
    if (po) pick(po);
    else if (hint) { step = null; show(reply(hint), { focus: ".skills-hints button" }); look(); }
    else if (button.dataset.do === "next") { step = (step + 1) % STEPS.length; show(STEPS[step](), { focus: '[data-do="next"]' }); }
    else if (button.dataset.do === "whatif") { const chosen = view.po?.score != null ? view.po : weak; step = null; show(about(chosen), {}); moving = true; draw({ focus: ".skills-move input" }); }
    else show(about(view.po), { focus: '[data-do="whatif"]' });
  });
  box.addEventListener("keydown", (event) => {
    const slice = event.target.closest("g[data-po]");
    if (slice && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); pick(slice.dataset.po); }
  });
  let typing;
  box.addEventListener("input", (event) => {
    const id = event.target.dataset.part;
    if (!id) return;
    moved[id] = Number(event.target.value);
    event.target.previousElementSibling.lastElementChild.textContent = one.format(moved[id]);
    draw({ speak: false });
    clearTimeout(typing);
    typing = setTimeout(type, 350);
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = field.value.trim();
    if (!question) return;
    const own = reply(question) || { title: "", text: [fill("unknown")], show: words.hmm };
    step = null;
    let answer = null;
    if ("claude" in form.dataset) {
      const body = new FormData(form);
      show({ thinking: true, text: [], po: view.po });
      look();
      const now = turn;
      calculator()?.act("signs");
      const response = await fetch(form.action, { method: "POST", body, signal: AbortSignal.timeout?.(20000) }).catch(() => null);
      answer = response?.ok ? await response.json().catch(() => null) : null;
      if (now !== turn) return;  // something else was chosen meanwhile
      calculator()?.act("");
    }
    if (!answer?.text) { field.value = ""; show(own); look(); return; }
    const pos = answer.outcomes.map(find).filter(Boolean);
    field.value = "";
    show({ said: true, title: "", text: [safe(answer.text)], ...(pos.length === 1 ? { po: pos[0] } : { lit: pos.length ? pos : null, show: words.found }) });
    calculator()?.act("found");
  });

  // Hello first.
  draw({ speak: false });
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const greet = () => {
    const now = turn, say = (text) => calculator().words(text.toLocaleUpperCase(lang));
    say(words.hello);
    if (calm) return;
    calculator().act("invite");
    setTimeout(() => { if (now === turn && !moving) say(words.ask_me); }, 3500);
  };
  if (inside.calculator) count(null); else inside.addEventListener("ready", () => count(view.po ? view.number ?? view.po.score : null), { once: true });
  if (calculator()) greet(); else canvas.addEventListener("ready", greet, { once: true });
})();
