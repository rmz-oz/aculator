// The projector's view of a reading session (decision 0015). It asks the server
// what changed and shows the sheets one at a time, however many came at once:
// handwriting beside what was read, the class filling up, the outcomes moving.
"use strict";
{
  const cfg = JSON.parse(document.getElementById("scan-stage").textContent);
  const S = cfg.strings;
  const $ = (id) => document.getElementById(id);
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const known = new Map();   // sheet id -> sheet, with its crops
  const shown = new Map();   // sheet id -> sheet, as on the screen
  const queue = [];
  let seal = "", figures = null, latest = null, first = 0, last = 0, playing = false, names = false;

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));

  function drawSheet(sheet) {
    $("who").textContent = names ? sheet.name : "";
    const boxes = $("boxes");
    boxes.toggleAttribute("data-many", sheet.scores.length > 7);
    const cells = sheet.scores.map((score, i) => `<div class="cell${sheet.sure[i] ? "" : " unsure"}">`
      + (sheet.crops[i] ? `<img src="${esc(sheet.crops[i])}" alt="">` : "")
      + `<b>${score ?? "0"}</b>${sheet.sure[i] ? "" : `<small>${esc(S.check)}</small>`}</div>`);
    const crop = sheet.crops[sheet.scores.length];
    cells.push(`<div class="cell sum">${crop ? `<img src="${esc(crop)}" alt="">` : ""}<b>${sheet.sum}</b>`
      + (sheet.total === null ? "" : sheet.total !== sheet.sum ? `<small>${esc(S.total_differs)}</small>`
        : sheet.sure[sheet.scores.length] ? "" : `<small>${esc(S.check)}</small>`) + "</div>");
    boxes.innerHTML = cells.join("");
    if (!calm) [...boxes.children].forEach((cell, i) => {
      cell.querySelector("img")?.animate([{ opacity: 0, transform: "translateY(-14px)" }, { opacity: 1, transform: "none" }], { duration: 220, delay: i * 22, fill: "backwards", easing: "ease-out" });
      cell.querySelector("b").animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160, delay: 110 + i * 22, fill: "backwards" });
    });
  }

  // One dot per student, stacked where sums fall together. Units: 100 wide.
  function drawDots() {
    const svg = $("dots"), W = 48, H = 17, base = 13.6;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const max = cfg.max_score, x = (v) => 0.8 + (Math.min(v, max) / max) * (W - 1.6);
    const sheets = [...shown.values()].sort((a, b) => a.id - b.id);
    const step = max / 25, bins = new Map();
    for (const s of sheets) { const k = Math.min(24, Math.floor(s.sum / step)); if (!bins.has(k)) bins.set(k, []); bins.get(k).push(s); }
    const tallest = Math.max(1, ...[...bins.values()].map((b) => b.length));
    const r = Math.min(0.85, (base - 0.4) / tallest / 2);
    if (!svg.querySelector("g")) {
      const ticks = [0, 25, 50, 75, 100].map((p) => `<text x="${x(p * max / 100)}" y="15.6">${Math.round(p * max / 100)}</text>`).join("");
      svg.insertAdjacentHTML("beforeend", `${ticks}<g></g><path class="marker" d="M0 14 l-.55 .95 h1.1 z"/><text class="mean" y="16.9"></text>`);
    }
    const g = svg.querySelector("g"), have = new Map([...g.children].map((c) => [Number(c.dataset.id), c]));
    for (const [k, list] of bins) list.forEach((s, i) => {
      const cx = x((k + 0.5) * step), cy = base - r - i * 2 * r;
      let c = have.get(s.id);
      if (!c) {
        c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        c.dataset.id = s.id; g.append(c);
        c.setAttribute("cx", cx); c.setAttribute("cy", cy);
        if (!calm) c.animate([{ transform: `translateY(${-cy - 1}px)` }, { transform: "none" }], { duration: 420, easing: "cubic-bezier(.5,0,.9,.6)" });
      }
      have.delete(s.id);
      c.setAttribute("cx", cx); c.setAttribute("cy", cy); c.setAttribute("r", r * 0.92);
      c.classList.toggle("new", s.id === latest);
    });
    for (const c of have.values()) c.remove();
    const mean = sheets.reduce((a, s) => a + s.sum, 0) / sheets.length;
    for (const el of svg.querySelectorAll(".marker, .mean")) el.style.transform = `translateX(${x(mean)}px)`;
    svg.querySelector(".mean").textContent = mean.toFixed(1);
    $("dots-text").textContent = `${sheets.length} ${S.many}, ${mean.toFixed(1)}`;
  }

  function drawQuestions() {
    const sheets = [...shown.values()], n = cfg.question_max.length, box = $("questions");
    box.toggleAttribute("data-many", n > 7);
    if (box.children.length !== n) {
      box.innerHTML = cfg.question_max.map((_, i) => `<div class="bar"><span>Q${i + 1}</span><i></i><span></span></div>`).join("");
    }
    cfg.question_max.forEach((max, i) => {
      const mean = sheets.reduce((a, s) => a + (s.scores[i] || 0), 0) / sheets.length / max;
      box.children[i].style.setProperty("--v", Math.min(1, mean));
      box.children[i].lastElementChild.textContent = `${Math.round(mean * 100)}%`;
    });
  }

  function drawOutcomes() {
    if (!figures) return;
    const box = $("outcomes");
    if (box.children.length !== figures.pos.length) {
      box.innerHTML = figures.pos.map((po) => `<div class="po none" title="${esc(po.description)}" style="--target:${figures.target}%"><span>${esc(po.code)}</span><i></i><b></b></div>`).join("");
    }
    figures.pos.forEach((po, i) => {
      const row = box.children[i];
      row.classList.toggle("none", po.after === null);
      row.classList.toggle("below", po.after !== null && !po.met);
      row.style.setProperty("--v", (po.after || 0) / 100);
      row.lastElementChild.textContent = po.after === null ? S.no_evidence : po.after.toFixed(1);
    });
  }

  function drawCount() {
    $("count").textContent = shown.size;
    $("count-label").textContent = shown.size === 1 ? S.one : S.many;
    const seconds = Math.round((last - first) / 1000);
    // Between the first and the last sheet. One photo of a pile has no such time.
    $("clock").textContent = seconds >= 5 ? S.seconds.replace("%(n)s", seconds) : "";
  }

  async function play() {
    if (playing) return;
    playing = true;
    if (document.body.dataset.state === "waiting" && queue.length) {
      document.body.dataset.state = "reading";
      await wait(calm ? 0 : 900);
    }
    while (queue.length) {
      const sheet = known.get(queue.shift());
      if (!sheet) continue;
      shown.set(sheet.id, sheet);
      latest = sheet.id;
      drawSheet(sheet); drawDots(); drawQuestions(); drawCount();
      // A photo brings a whole pile: play it faster the longer the pile.
      await wait(calm ? 0 : Math.max(260, 900 - queue.length * 60));
    }
    drawOutcomes();
    playing = false;
  }

  async function poll() {
    try {
      const query = seal ? `?seen=${encodeURIComponent(seal)}&has=${[...known.keys()].join(",")}` : "";
      const data = await (await fetch(cfg.data + query, { credentials: "same-origin" })).json();
      if (data.sheets && data.seal !== seal) {
        const opening = !seal;
        seal = data.seal;
        figures = { target: data.target, pos: data.pos };
        const alive = new Set(data.sheets.map((s) => s.id));
        for (const id of known.keys()) if (!alive.has(id)) { known.delete(id); shown.delete(id); }
        for (const sheet of data.sheets) {
          const old = known.get(sheet.id);
          known.set(sheet.id, { ...sheet, crops: sheet.crops || old?.crops || [] });
          const time = Date.parse(sheet.version);
          if (!old) { if (!first || time < first) first = time; if (time > last) last = time; }
          if (opening) shown.set(sheet.id, known.get(sheet.id));
          else if (!old) queue.push(sheet.id);
          else if (shown.has(sheet.id)) shown.set(sheet.id, known.get(sheet.id));
        }
        if (opening && data.sheets.length) {
          // Opened in the middle of a reading: show where it stands, without a replay.
          document.body.dataset.state = "reading";
          latest = data.sheets[data.sheets.length - 1].id;
        }
        if (shown.size) {
          if (shown.has(latest)) drawSheet(shown.get(latest));
          drawDots(); drawQuestions(); drawCount();
        }
        if (!queue.length && !playing) drawOutcomes();  // otherwise after the pile
        play();
      }
    } catch (e) { /* the next poll tries again */ }
    setTimeout(poll, 700);
  }

  const toggleNames = () => {
    names = !names;
    $("names").setAttribute("aria-pressed", names);
    if (shown.has(latest)) $("who").textContent = names ? shown.get(latest).name : "";
  };
  const toggleFull = () => (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.());
  $("names").addEventListener("click", toggleNames);
  $("full").addEventListener("click", toggleFull);
  document.addEventListener("keydown", (event) => {
    if (event.metaKey || event.ctrlKey || event.altKey) return;
    if (event.key === "n") toggleNames();
    if (event.key === "f") toggleFull();
  });
  poll();
}
