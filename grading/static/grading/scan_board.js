// Computer side of reading cover sheets (decision 0014): the table fills in
// as the phone reads, marked cells are the ones to look at, a typed cell is
// saved at once, and the sums go to the import preview as a CSV file.
"use strict";
{
  const cfg = JSON.parse(document.getElementById("scan-board").textContent);
  const S = cfg.strings;
  const body = document.querySelector("#scan-table tbody");
  const summary = document.getElementById("scan-summary");
  const csrf = document.querySelector("[name=csrfmiddlewaretoken]")?.value;
  const progress = document.getElementById("scan-progress");
  const analysis = document.getElementById("scan-questions");
  const latest = document.getElementById("scan-latest");
  const approved = document.getElementById("scan-approved");
  const calculator = document.getElementById("scan-calculator");
  document.getElementById("scan-download")?.addEventListener("click", () => calculator.calculator?.act("send"));
  const toSheets = document.getElementById("scan-sheets");
  toSheets?.addEventListener("click", async () => {
    if (!rows.length) return;
    await saving;
    if (await googleSheet(document.getElementById("scan-download").href)) calculator.calculator?.act("send");
  });
  let typed = null, saving = Promise.resolve();  // corrections go out one after another
  let questions = [], rows = [], missing = [], enrolled = 0, editing = false, signature = "";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const number = (n) => (n === null ? "" : n.toLocaleString(document.documentElement.lang, { maximumFractionDigits: 2 }));
  const sum = (r) => Math.round(r.scores.reduce((a, s) => a + (s || 0), 0) * 100) / 100;

  const icon = (name) => `<svg class="icon" aria-hidden="true"><use href="${esc(document.getElementById("scan-read").dataset.icons)}#${name}"/></svg>`;
  // Without a mark, or with one above the points, a row cannot be approved.
  const wrong = (r, i) => r.scores[i] === null || r.scores[i] > cfg.question_max[i];

  function flags(r, i) {
    const out = [];
    const edited = r.edited.includes(i);
    if (r.scores[i] === null) out.push(S.empty);
    else if (r.scores[i] > cfg.question_max[i]) out.push(S.over.replace("{mark}", number(r.scores[i])).replace("{max}", number(cfg.question_max[i])).replace("{part}", cfg.labels[i]));
    if (!edited && !out.length && r.confidence[i] < cfg.confident) out.push(S.check);
    return out;
  }

  function render() {
    document.getElementById("scan-read").toggleAttribute("data-empty", !rows.length);
    body.parentElement.toggleAttribute("data-no-total", rows.every((r) => r.total === null));
    let toCheck = 0;
    const waiting = rows.filter((r) => !r.approved), done = rows.filter((r) => r.approved);
    const key = document.activeElement?.closest(".paper-keys button"), at = key && [key.closest("tr").dataset.student, key.matches(".approve") ? ".approve" : ".reread"];
    body.innerHTML = waiting.map((r) => {
      const cells = r.scores.map((s, i) => {
        const f = flags(r, i);
        toCheck += f.length ? 1 : 0;
        const crop = r.crops[i] ? `<img src="${esc(r.crops[i])}" alt="">` : "";
        return `<td class="${f.length ? "flag" : ""}${r.edited.includes(i) ? " edited" : ""}" data-why="${esc(f.join(" "))}">`
          + `<input inputmode="numeric" aria-label="${esc(r.student)} ${esc(cfg.labels[i])}" data-q="${i}" value="${number(s)}">${crop}</td>`;
      }).join("");
      const total = sum(r);
      const differs = r.total !== null && r.total !== total;
      // A total read with doubt may hide a wrong addition: ask for a look at it too.
      const unsure = r.total !== null && r.confidence[r.scores.length] < cfg.confident;
      toCheck += differs || unsure ? 1 : 0;
      const totalCrop = r.crops[r.scores.length] ? `<img src="${esc(r.crops[r.scores.length])}" alt="">` : "";
      const who = cfg.covers
        ? `<th scope="row"><input class="who" data-who="number" maxlength="150" autocomplete="off" aria-label="${esc(S.number)}, ${esc(r.name || r.student)}" value="${esc(r.number)}"></th>`
          + `<td><input class="who name" data-who="name" maxlength="150" autocomplete="off" aria-label="${esc(S.name)}, ${esc(r.student)}" value="${esc(r.name || (r.number ? "" : r.student))}"${r.in_class ? " readonly" : ""}></td>`
        : `<th scope="row">${esc(r.student)}<span class="muted"> ${esc(r.name)}</span></th>`;
      const why = differs ? S.total_differs.replace("{total}", number(r.total)).replace("{sum}", number(total)) : unsure ? S.total_check : "";
      return `<tr data-student="${esc(r.student)}">${who}${cells}`
        + `<td class="num">${number(total)}</td><td class="${differs || unsure ? "flag" : ""}" ${why ? ` tabindex="0" data-why="${esc(why)}"` : ""}>${number(r.total)}${totalCrop}</td>`
        + `<td class="paper-keys"><button type="button" class="key approve" aria-pressed="false" title="${esc(S.approve)}" aria-label="${esc(S.approve)}, ${esc(r.name || r.student)}">${icon("check")}</button>`
        + `<button type="button" class="key reread" title="${esc(S.reread)}" aria-label="${esc(S.reread)}, ${esc(r.name || r.student)}">${icon("again")}</button></td></tr>`;
    }).join("");
    if (at) [...body.rows].find((r) => r.dataset.student === at[0])?.querySelector(at[1]).focus({ preventScroll: true });
    summary.textContent = !rows.length ? S.waiting : waiting.length ? `${rows.length} ${S.sheets}, ${toCheck} ${S.to_check}, ${S.n_approved.replace("{n}", done.length)}` : S.all_approved.replace("{n}", done.length);
    body.closest(".scroll").hidden = Boolean(rows.length) && !waiting.length;
    // An approved paper leaves the table for the short list under it, where it can be taken back.
    approved.hidden = !done.length;
    approved.querySelector("summary").textContent = S.n_papers.replace("{n}", done.length);
    approved.querySelector("tbody").innerHTML = done.map((r) => `<tr data-student="${esc(r.student)}">${cfg.covers ? `<th scope="row">${esc(r.number)}</th><td>${esc(r.name || (r.number ? "" : r.student))}</td>` : `<th scope="row">${esc(r.student)}<span class="muted"> ${esc(r.name)}</span></th>`}`
      + `${r.scores.map((s) => `<td class="num">${number(s)}</td>`).join("")}<td class="num"><b>${number(sum(r))}</b></td>`
      + `<td><button type="button" class="action" data-back aria-label="${esc(S.back)}, ${esc(r.name || r.student)}">${esc(S.back)}</button></td></tr>`).join("");
    if (enrolled) {
      const head = S.progress.replace("%(read)s", enrolled - missing.length).replace("%(enrolled)s", enrolled);
      const shown = missing.slice(0, 12).join(", ") + (missing.length > 12 ? ` +${missing.length - 12}` : "");
      progress.textContent = missing.length ? `${head} ${S.missing} ${shown}` : `${head} ${S.all_read}`;
    }
  }

  // The calculator types the sum of the sheet that came in last; red when it is
  // not the total the grader wrote, or a question is over its maximum.
  function showLatest() {
    const row = rows[0];
    const now = rows.find((r) => !r.approved);  // the heading is the paper to look at
    const id = now && (cfg.covers ? now.number : now.student), most = cfg.question_max.reduce((a, m) => a + m, 0);
    const parts = now ? [[S.latest[0], id], [S.latest[1], now.name || (id ? "" : now.student)], [S.latest[2], `${number(sum(now))} / ${number(most)}`]] : [];
    latest.innerHTML = parts.filter(([, value]) => value).map(([label, value]) => `<span>${esc(label)}: <b>${esc(value)}</b></span>`).join(" ");
    if (!calculator.calculator) return;  // still loading, or no WebGL
    const text = row ? number(sum(row)) : "0", key = row ? `${row.student} ${text}` : "";
    if (key === typed) return;
    const wrong = row && ((row.total !== null && row.total !== sum(row)) || row.scores.some((s, i) => s !== null && s > cfg.question_max[i]));
    const all = Boolean(row) && enrolled > 0 && !missing.length;
    calculator.calculator.type({ text, tone: !row ? "plain" : wrong ? "low" : "good", hop: all });
    calculator.calculator.act(!row ? "scan" : wrong ? "" : all ? "party" : "stamp", all ? 3.4 : 1.8);
    typed = key;
  }

  // In points, not percent: "7.2 of 9". A mark over the maximum or an empty box is a reading to check and stays out.
  function renderQuestions() {
    analysis.hidden = rows.length < 2;
    const line = (q) => {
      const max = number(q.max), checks = rows.filter((r) => flags(r, q.number - 1).length).length;
      return `<tr><th scope="row">${esc(cfg.labels[q.number - 1])}${q.topic ? `<span class="topic">${esc(q.topic)}</span>` : ""}</th>`
        + `<td class="num">${q.points === null ? "" : esc(S.of.replace("{mean}", number(q.points)).replace("{max}", max))}</td>`
        + `<td class="num">${q.least === null ? "" : `${number(q.least)} - ${number(q.most)}`}</td><td class="num">${q.full}</td><td class="num">${q.low}</td>`
        + `<td>${esc(q.los.join(", "))}</td><td>${[checks ? S.cells.replace("{n}", checks) : "", q.note ? S[q.note] : ""].filter(Boolean).map(esc).join(", ")}</td></tr>`;
    };
    analysis.querySelector("tbody").innerHTML = questions.map(line).join("");
  }

  // Why a cell is marked, beside the pointer or the keyboard focus.
  const why = document.getElementById("cell-why");
  let shown = null;
  function explain(cell) {
    const text = cell?.isConnected && cell.dataset.why;
    shown = text ? cell : null;
    why.hidden = !text;
    if (!text) return;
    why.textContent = text;
    const at = cell.getBoundingClientRect(), wide = why.offsetWidth, below = at.bottom + 8 + why.offsetHeight < innerHeight;
    why.style.left = `${Math.max(8, Math.min(at.left, innerWidth - wide - 8))}px`;
    why.style.top = `${below ? at.bottom + 8 : at.top - 8 - why.offsetHeight}px`;
    (cell.querySelector("input") || cell).setAttribute("aria-describedby", "cell-why");
  }
  function tell(button, text) {
    button.dataset.why = text;
    explain(button);
    setTimeout(() => { button.classList.remove("sure"); delete button.dataset.why; if (shown === button) explain(null); }, 4000);
  }
  const focused = () => (body.contains(document.activeElement) ? document.activeElement.closest("td") : null);
  body.addEventListener("pointerover", (event) => explain(event.target.closest("[data-why]") || focused()));
  body.addEventListener("pointerleave", () => explain(focused()));
  body.addEventListener("focusin", (event) => explain(event.target.closest("td")));
  body.addEventListener("focusout", () => explain(null));
  addEventListener("scroll", () => explain(shown), { passive: true, capture: true });
  addEventListener("keydown", (event) => { if (event.key === "Escape") explain(null); });

  // `after` is done before the next correction leaves: a new number is the key of the row from then on.
  const send = (url, values, after = () => {}) => {
    const go = () => fetch(url, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify(values()) }).then(after);
    const sent = saving.then(go);
    saving = sent.catch(() => {}).then(() => { signature = ""; });
    return sent;
  };
  async function rename(input) {
    const line = input.closest("tr"), field = (name) => line.querySelector(`[data-who=${name}]`);
    const number = field("number").value, name = field("name").value;
    input.setCustomValidity("");
    const problem = await send(cfg.who, () => ({ student: line.dataset.student, number, name }), async (reply) => {
      const answer = await reply.json();
      if (!answer.ok) return answer.problem;
      const row = rows.find((r) => r.student === line.dataset.student);
      if (row) Object.assign(row, { student: answer.student, number: answer.number, name: answer.name, in_class: answer.in_class });
      line.dataset.student = answer.student;
      if (answer.in_class || field("name").value === name) field("name").value = answer.name || (answer.number ? "" : answer.student);
      field("name").readOnly = answer.in_class;
      return "";
    }).catch(() => S.not_saved);
    if (problem) { input.setCustomValidity(problem); input.reportValidity(); }
  }

  async function poll() {
    await saving;
    if (!editing) {
      try {
        const before = saving, data = await (await fetch(cfg.rows, { credentials: "same-origin" })).json();
        if (data.columns !== cfg.question_max.length) { location.reload(); return; }  // the first cover page named the parts
        const next = JSON.stringify([data.rows, data.missing]);
        // Somebody began to type meanwhile: what came is older than what they see.
        if (!editing && before === saving && next !== signature) { signature = next; rows = data.rows; missing = data.missing; enrolled = data.enrolled; questions = data.questions; render(); renderQuestions(); drawFlow(); }
        showLatest();
      } catch (e) { /* next poll */ }
    }
    setTimeout(poll, 2000);
  }

  body.addEventListener("focusin", (event) => { editing = event.target.matches("input"); });
  body.addEventListener("focusout", () => { editing = false; });
  body.addEventListener("change", async (event) => {
    const input = event.target.closest("input");
    if (!input) return;
    if (input.dataset.who) { rename(input); return; }
    const value = input.value.trim(), line = input.closest("tr");
    if (value !== "" && !/^\d{1,2}([.,]\d{1,2})?$/.test(value)) { input.setCustomValidity("0-99"); input.reportValidity(); return; }
    input.setCustomValidity("");
    const mark = value === "" ? null : Number(value.replace(",", "."));
    // The row answers at once; the table itself waits until nobody is typing.
    const row = rows.find((r) => r.student === line.dataset.student), i = Number(input.dataset.q);
    if (row) {
      row.scores[i] = mark;
      if (!row.edited.includes(i)) row.edited.push(i);
      if (wrong(row, i)) row.approved = false;
      const cell = input.closest("td"), left = flags(row, i);
      cell.classList.toggle("flag", left.length > 0);
      cell.classList.add("edited");
      cell.dataset.why = left.join(" ");
      explain(cell);
      cell.closest("tr").querySelector("td.num").textContent = number(sum(row));
    }
    await send(cfg.edit, () => ({ student: line.dataset.student, question: i, value: mark }));
  });

  body.addEventListener("click", async (event) => {
    const button = event.target.closest(".paper-keys button");
    if (!button) return;
    const line = button.closest("tr"), who = () => ({ student: line.dataset.student });
    if (button.matches(".approve")) {
      const row = rows.find((r) => r.student === line.dataset.student), at = row.scores.findIndex((_s, i) => wrong(row, i));
      if (at >= 0) {  // to the mark that is in the way
        line.querySelector(`[data-q="${at}"]`).focus();
        return;
      }
      const done = await send(cfg.approve, () => ({ ...who(), approved: true }), (answer) => answer.ok).catch(() => false);
      if (!done) { tell(button, S.not_saved); return; }
      button.setAttribute("aria-pressed", "true");  // green for a moment, then the row goes
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches) await line.animate([{ opacity: 1 }, { opacity: 1, offset: 0.4 }, { opacity: 0 }], { duration: 480, easing: "ease-in", fill: "forwards" }).finished;
      const next = (line.nextElementSibling || line.previousElementSibling)?.dataset.student, now = rows.find((r) => r.student === line.dataset.student);
      if (!now) return;  // read again meanwhile
      now.approved = true;
      now.edited = [...now.scores.keys(), now.scores.length];
      render();
      showLatest();
      // On to the next paper, so that a pile goes with one key.
      if (next) [...body.rows].find((r) => r.dataset.student === next)?.querySelector(".approve").focus({ preventScroll: true });
      else approved.querySelector("summary").focus({ preventScroll: true });
      calculator.calculator?.act(rows.every((r) => r.approved) ? "party" : "stamp", 1.8);
      return;
    }
    // The row goes away for good, so the arrow asks for a second press.
    if (!button.classList.contains("sure")) {
      button.classList.add("sure");
      tell(button, S.sure);
      return;
    }
    button.disabled = true;
    await send(cfg.reread, who);
  });

  approved.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-back]");
    if (!button) return;
    const student = button.closest("tr").dataset.student;
    button.disabled = true;
    if (!await send(cfg.approve, () => ({ student, approved: false }), (answer) => answer.ok).catch(() => false)) { button.disabled = false; button.textContent = S.not_saved; return; }
    const row = rows.find((r) => r.student === student);
    if (!row) return;
    row.approved = false;
    row.edited = [];
    render();
    showLatest();
    [...body.rows].find((r) => r.dataset.student === student)?.querySelector("input").focus();
  });

  // Questions, LOs and POs with the class means, joined by lines as thick as their level (faculty.py counts the same way).
  const flow = document.getElementById("scan-flow");
  const narrow = window.matchMedia("(max-width: 700px)");
  narrow.addEventListener("change", () => { if (flow && !flow.hidden) drawFlow(); });
  // At most two lines of about `most` letters, whole words only.
  function folded(text, most) {
    const lines = [""];
    for (const word of text.split(" ").filter(Boolean)) {
      if (lines.at(-1) && `${lines.at(-1)} ${word}`.length > most) lines.push("");
      lines[lines.length - 1] = `${lines.at(-1)} ${word}`.trim();
    }
    return lines[0] ? (lines.length > 2 ? [lines[0], `${lines[1]}…`] : lines) : [];
  }
  function drawFlow() {
    const { levels, matrix, los, pos, columns } = cfg.flow || {};
    if (!flow || !levels || questions.length !== columns.length) return;
    const mean = Object.fromEntries(columns.map(([name], i) => [name, questions[i]?.mean ?? null]));
    const most = Object.fromEntries(columns);
    const share = (pairs) => { const all = pairs.reduce((sum, [w]) => sum + w, 0); return all ? pairs.reduce((sum, [w, v]) => sum + w * v, 0) / all : null; };
    const lo = Object.fromEntries(Object.keys(los).map((code) => [code, share(Object.keys(levels).filter((q) => levels[q][code] && mean[q] != null).map((q) => [levels[q][code] * most[q], mean[q]]))]));
    const po = Object.fromEntries(Object.keys(pos).map((code) => [code, share(Object.keys(matrix[code]).filter((l) => lo[l] != null).map((l) => [matrix[code][l], lo[l]]))]));
    const sides = [[S.topics, mean, {}], [S.outcomes, lo, los], [S.programs, po, pos]].map(([title, values, texts]) => ({ title, values, texts, names: Object.keys(values) }));
    // A phone has room for the codes only; there the names come with a tap.
    const small = narrow.matches, W = small ? 350 : 960, half = small ? [30, 30, 30] : [44, 122, 92];
    const H = 58 + Math.max(...sides.map((side, s) => side.names.length * (s === 1 && !small ? 92 : 62)));
    const X = small ? [30, 175, 320] : [44, 460, 868], at = (side, i) => 58 + (H - 58) * (i + 0.5) / sides[side].names.length;
    const lines = [];
    sides[0].names.forEach((q, i) => sides[1].names.forEach((l, j) => { if (levels[q]?.[l]) lines.push([0, i, j, levels[q][l], q, l]); }));
    sides[1].names.forEach((l, i) => sides[2].names.forEach((p, j) => { if (matrix[p][l]) lines.push([1, i, j, matrix[p][l], l, p]); }));
    const curves = lines.map(([side, i, j, level, from, to]) => {
      const x = X[side] + half[side] + 2, z = X[side + 1] - half[side + 1] - 2, y = at(side, i), v = at(side + 1, j), m = (x + z) / 2;
      return `<g data-from="${side}:${esc(from)}" data-to="${side + 1}:${esc(to)}" data-side="${side}"><path d="M${x} ${y}C${m} ${y} ${m} ${v} ${z} ${v}" stroke-width="${level * 1.3}"/><text x="${side ? z - 16 : x + 16}" y="${side ? v + (y - v) * 0.02 : y}">${level}</text></g>`;
    }).join("");
    const edge = ["start", "middle", "end"];
    const nodes = sides.map((side, s) => `<text class="side" x="${[0, X[1], W][s]}" y="20" style="text-anchor:${edge[s]}">${esc(small ? S.flow_short[s] : side.title)}</text>` + side.names.map((name, i) => {
      const value = side.values[name], y = at(s, i), said = small ? [] : folded(side.texts[name] || "", s === 1 ? 32 : 24), tall = 54 + (said.length > 1 ? 18 : 0);
      // A question's mean is a share of its points; an LO or PO score is a weighted mean, not a percentage.
      const mark = value == null ? "–" : s ? Math.round(value) : (value / 100).toLocaleString(document.documentElement.lang, { style: "percent" });
      const inside = said.length
        ? `<text y="${y - tall / 2 + 18}" x="${X[s]}">${esc(name)} <tspan class="value" dx="6">${mark}</tspan></text>` + said.map((line, k) => ` <text class="said" x="${X[s]}" y="${y - tall / 2 + 39 + k * 18}">${esc(line)}</text>`).join("")
        : `<text x="${X[s]}" y="${y - 7}">${esc(name)}</text> <text class="value" x="${X[s]}" y="${y + 16}">${mark}</text>`;
      return `<g class="node" tabindex="0" role="button" data-node="${s}:${esc(name)}" data-side="${s}"><rect x="${X[s] - half[s]}" y="${y - tall / 2}" width="${half[s] * 2}" height="${tall}" rx="12"/>${inside}</g>`;
    }).join("")).join("");
    flow.querySelector(".scroll").innerHTML = `<svg viewBox="0 0 ${W} ${H}">${curves}${nodes}</svg>`;
    flow.hidden = false;
  }
  function follow(node) {
    const id = node?.dataset.node, on = new Set([id]), say = flow.querySelector("p");
    // Forwards from a question, backwards from a PO, both ways from an LO.
    const all = [...flow.querySelectorAll("[data-from]")], picked = new Set();
    const walk = (key, a, b) => all.filter((line) => line.dataset[a] === key).forEach((line) => { picked.add(line); on.add(line.dataset[b]); walk(line.dataset[b], a, b); });
    if (id) { walk(id, "from", "to"); walk(id, "to", "from"); }
    flow.classList.toggle("following", Boolean(id));
    all.forEach((line) => line.classList.toggle("on", picked.has(line)));
    flow.querySelectorAll(".node").forEach((n) => n.classList.toggle("on", on.has(n.dataset.node)));
    const name = id?.slice(2), text = cfg.flow.los[name] || cfg.flow.pos[name];
    const near = all.filter((line) => line.dataset.from === id || (id?.[0] === "2" && line.dataset.to === id));
    say.textContent = !id ? "" : text ? `${name}: ${text}` : near.map((line) => S.flow_about.replace("{from}", line.dataset.from.slice(2)).replace("{level}", line.querySelector("text").textContent).replace("{to}", line.dataset.to.slice(2))).join(", ");
  }
  ["pointerover", "focusin", "click"].forEach((kind) => flow?.addEventListener(kind, (event) => { const node = event.target.closest(".node"); if (node) follow(node); }));
  flow?.addEventListener("pointerleave", () => follow(flow.querySelector(".node:focus-visible")));
  flow?.addEventListener("focusout", (event) => { if (!flow.contains(event.relatedTarget)) follow(null); });

  // The instructor's LO and PO file: first what it says, then, on their word, the scores follow it.
  const file = document.getElementById("levels-file");
  function panel(title, html) {
    document.querySelector("dialog.google-sheet")?.remove();
    const box = Object.assign(document.createElement("dialog"), { className: "google-sheet levels", innerHTML: `<h2 id="levels-title" tabindex="-1" autofocus>${esc(title)}</h2>${html}` });
    box.setAttribute("aria-labelledby", "levels-title");
    box.addEventListener("click", (event) => { if (event.target === box || event.target.closest("[data-close]")) box.close(); });
    box.addEventListener("close", () => box.remove());
    document.body.append(box);
    box.showModal();
    return box;
  }
  const grid = (corner, heads, lines) => `<div class="scroll" tabindex="0"><table class="scan-table"><thead><tr><th>${esc(corner)}</th>${heads.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${Object.entries(lines).map(([name, row]) => `<tr><th scope="row">${esc(name)}</th>${heads.map((h) => `<td class="num">${row[h] || ""}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  async function levels(sure) {
    const body = new FormData();
    body.append("file", file.files[0]);
    if (sure) body.append("sure", "1");
    try { return await (await fetch(cfg.levels, { method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": csrf }, body })).json(); } catch { return { problem: S.failed }; }
  }
  const closing = `<div class="actions"><button type="button" class="action quiet" data-close>${esc(S.close)}</button></div>`;
  document.getElementById("levels-add")?.addEventListener("click", () => file.click());
  file?.addEventListener("change", async () => {
    if (!file.files.length) return;
    panel(S.looking, "");
    const found = await levels();
    if (!found.los) { panel(found.problem || S.failed, closing); file.value = ""; return; }
    const say = (text, what) => (what.length ? `<p>${esc(text.replace("{what}", what.join(", ")))}</p>` : "");
    const box = panel(S.levels_title.replace("{file}", found.file), grid(S.question, found.codes, found.los)
      + say(S.levels_nothing, found.nothing) + say(S.levels_unknown, found.unknown) + say(S.levels_other, found.other)
      + (found.pos.length ? `<h3>${esc(S.levels_pos)}</h3>${grid("PO", found.codes, found.matrix)}` : "")
      + (found.changed ? `<p>${esc(S.levels_changed.replace("{n}", found.changed))}</p>` : "")
      + `<div class="actions"><button type="button" class="action" data-use>${esc(S.levels_use)}</button><button type="button" class="action quiet" data-close>${esc(S.leave)}</button></div>`);
    box.addEventListener("close", () => { file.value = ""; });
    box.querySelector("[data-use]").addEventListener("click", async (event) => {
      event.target.disabled = true;
      const done = await levels(true);
      if (done.ok) location.reload(); else panel(done.problem || S.failed, closing);
    });
  });

  // The sums as student_number,score, put into the import form's file input.
  document.getElementById("scan-import")?.addEventListener("submit", (event) => {
    const over = rows.filter((r) => sum(r) > cfg.max_score || r.scores.some((s, i) => s !== null && s > cfg.question_max[i]));
    if (over.length) {
      event.preventDefault();
      summary.textContent = `${S.fix_first} ${over.map((r) => r.student).join(", ")}`;
      summary.dataset.tone = "warn";
      return;
    }
    summary.dataset.tone = "";
    const lines = ["student_number,score", ...rows.map((r) => `${r.student},${sum(r)}`)];
    const file = new File([lines.join("\n") + "\n"], "scanned_sheets.csv", { type: "text/csv" });
    const input = event.target.querySelector("input[type=file]");
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;
    if (!rows.length) event.preventDefault();
  });

  render();
  poll();
}
