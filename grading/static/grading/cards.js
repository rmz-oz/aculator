// Courses as a list and one big card. window.shelf(box) builds the keys of the terms and the list from the cards in the box;
// calendar.js calls it again after each drawing. window.slider(bar) moves the dark key under the pressed name.
"use strict";
(() => {
  const make = (tag, className, text = "") => Object.assign(document.createElement(tag), { className, textContent: text });

  window.slider = (bar) => {
    let thumb = bar.querySelector(".thumb");
    const place = (still) => {
      const on = bar.querySelector("[aria-pressed=true]");
      if (!on || !on.offsetWidth) return;
      if (still) thumb.style.transition = "none";
      Object.assign(thumb.style, { left: `${on.offsetLeft}px`, width: `${on.offsetWidth}px` });
      if (still) { thumb.getBoundingClientRect(); thumb.style.transition = ""; }
      bar.scrollLeft = on.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2;
    };
    if (!thumb) {
      thumb = make("i", "thumb");
      bar.prepend(thumb);
      bar.classList.add("slides");
      new ResizeObserver(() => place(true)).observe(bar);  // also when a hidden part of the page opens
    }
    place();
  };

  window.shelf = (box) => {
    const cards = [...box.querySelectorAll("[data-code]")];
    if (!cards.length) return;
    const groups = [...box.querySelectorAll(".shelf-term")], home = (card) => card.closest(".shelf-term");
    const list = make("div", "shelf-list"), stage = make("div", "shelf-stage"), before = box.known;
    list.setAttribute("role", "group");
    list.setAttribute("aria-label", box.dataset.list);
    box.known = new Set(cards.map((c) => c.id));
    let bar = null;

    if (groups.length > 1) {
      bar = make("div", "switch terms");
      bar.setAttribute("role", "group");
      bar.setAttribute("aria-label", box.dataset.terms);
      groups.forEach((g) => {
        const b = make("button", "", g.dataset.term);
        b.type = "button";
        b.addEventListener("click", () => choose(first(g)));
        bar.append(b);
      });
      box.before(bar);
    }
    stage.append(...(groups.length ? groups : cards));
    box.append(list, stage);
    box.classList.add("is-shelf");

    // What waits for marks comes first to hand, then a course that has something to show.
    function first(group) {
      const own = cards.filter((c) => home(c) === group);
      return own.find((c) => Number(c.dataset.late)) || own.find((c) => c.dataset.state) || own[0];
    }
    function draw(group, chosen) {
      list.replaceChildren(...cards.filter((c) => home(c) === group).map((c) => {
        const b = make("button", "shelf-item");
        b.type = "button";
        if (c.dataset.course) b.dataset.course = c.dataset.course;
        b.append(make("b", "", c.dataset.code), make("span", "shelf-name", c.dataset.name), make("span", `shelf-state${Number(c.dataset.late) ? " below" : ""}`, c.dataset.state || ""));
        b.addEventListener("click", () => choose(c, true));
        b.setAttribute("aria-pressed", String(c === chosen));
        b.card = c;
        return b;
      }));
    }
    function show() {
      const on = list.querySelector("[aria-pressed=true]");
      if (!on) return;
      list.scrollLeft = on.offsetLeft - (list.clientWidth - on.offsetWidth) / 2;
      if (on.offsetTop + on.offsetHeight > list.scrollTop + list.clientHeight || on.offsetTop < list.scrollTop) list.scrollTop = on.offsetTop - list.clientHeight / 2;
    }
    function choose(card, keep) {
      const group = home(card);
      if (!keep || !list.children.length) draw(group, card);
      [...list.children].forEach((b) => b.setAttribute("aria-pressed", String(b.card === card)));
      groups.forEach((g, i) => { g.hidden = g !== group; bar?.querySelectorAll("button")[i].setAttribute("aria-pressed", String(g === group)); });
      cards.forEach((c) => { c.hidden = c !== card; });
      box.chosen = card.id;
      show();
      if (bar) window.slider(bar);
      if (ready && "shelf" in box.dataset) window.history.replaceState(window.history.state, "", `#${card.id}`);  // Back returns to the same course
    }
    let ready = false;
    const asked = () => cards.find((c) => c.id === location.hash.slice(1));
    const fresh = before && cards.find((c) => !before.has(c.id));  // a course just set up
    choose(fresh || cards.find((c) => c.id === box.chosen) || asked() || first(home(cards[0])));
    ready = true;
    new ResizeObserver(show).observe(list);  // also when a hidden part of the page opens
    if ("shelf" in box.dataset) addEventListener("hashchange", () => { if (asked()) choose(asked()); });
  };

  // A slice of the small ring opens its outcome in the place of the marks.
  function rings(box) {
    const words = JSON.parse(document.getElementById("card-words").textContent), one = new Intl.NumberFormat(document.documentElement.lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 }), percent = new Intl.NumberFormat(document.documentElement.lang, { style: "percent" });
    const safe = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
    const say = (key, values) => safe(words[key]).replace(/\{(\w+)\}/g, (_, name) => safe(values[name]));
    const key = (name) => `<span class="key" aria-hidden="true"><svg class="icon"><use href="${safe(words.icons)}#${name}"/></svg></span>`;
    box.querySelectorAll(".mini-ring").forEach((ring) => {
      const card = ring.closest(".card"), top = card.querySelector(".card-top"), panel = card.querySelector(".card-outcome"), works = card.querySelector(".works"), middle = ring.querySelector("text"), count = middle.textContent.trim();
      const slices = [...ring.querySelectorAll("[data-outcome]")];
      let open = null, loaded = null;
      const show = (slice) => { middle.textContent = slice ? slice.dataset.score : count; middle.classList.toggle("words", /[^\d.,]/.test(middle.textContent.trim())); middle.classList.toggle("long", /[.,]/.test(middle.textContent)); };
      show(null);
      ring.setAttribute("role", "group");
      async function choose(slice) {
        open = slice === open ? null : slice;
        slices.forEach((s) => s.setAttribute("aria-pressed", String(s === open)));
        ring.classList.toggle("has-open", Boolean(open));
        show(open);
        panel.hidden = !open; works.hidden = Boolean(open);
        if (!open) return;
        const { outcome, name, score } = open.dataset, low = open.classList.contains("low"), thin = open.classList.contains("thin-slice"), now = open;
        const head = `<button type="button" class="key-link" data-close>${key("next")}<span class="sr-only">${safe(words.back)}</span></button><h4>${safe(name)} <b class="${thin ? "" : low ? "below" : "po"}">${safe(score)}</b></h4>`;
        panel.innerHTML = `<div class="outcome-head">${head}</div><p>${safe(words.wait)}</p>`;
        loaded ||= fetch(top.dataset.measured, { headers: { Accept: "application/json" } }).then((r) => (r.ok ? r.json() : Promise.reject(r)));
        const found = await loaded.catch(() => { loaded = null; return null; });
        if (open !== now) return;
        const d = found?.[outcome];
        panel.innerHTML = `<div class="outcome-head">${head}</div>` + (d?.thin ? `<p>${safe(d.text)}</p><p>${safe(words.thin)}.</p>` : d ? `<p>${safe(d.text)}</p><p><strong>${say("reach", { n: d.reached, all: d.students, target: words.target })}</strong></p><h5>${safe(words.from)}</h5><ul>${d.parts.map((p) => `<li><strong>${safe(p.name)}</strong><span>${say("counts", { n: percent.format(p.share / 100) })}</span><i><i class="${p.score < words.target ? "low" : ""}" style="width:${p.score}%"></i></i><b class="${p.score < words.target ? "below" : "po"}">${one.format(p.score)}</b></li>`).join("")}</ul>` : `<p>${safe(words.failed)}</p>`);
      }
      slices.forEach((s) => {
        s.setAttribute("role", "button");
        s.setAttribute("tabindex", "0");
        s.setAttribute("aria-pressed", "false");
        s.setAttribute("aria-label", `${s.dataset.name} ${s.dataset.score}`);
        s.addEventListener("click", () => choose(s));
        s.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(s); } });
        s.addEventListener("pointerenter", () => show(s));
        s.addEventListener("pointerleave", () => show(open));
      });
      panel.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) { const last = open; choose(open); last.focus(); } });
    });
  }
  document.querySelectorAll("[data-shelf]").forEach((box) => { window.shelf(box); rings(box); });
})();
