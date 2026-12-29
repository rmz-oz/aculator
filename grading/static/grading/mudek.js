// The head's MÜDEK page: what happens to the outcomes when a course is taken away.
"use strict";
(() => {
  const page = document.querySelector("[data-visit]");
  if (!page) return;
  const box = page.querySelector("[data-without]"), words = box.dataset, target = Number(words.target);
  const outcomes = JSON.parse(document.getElementById("supports-data").textContent), courses = new Map(), gone = new Set();
  outcomes.forEach((o) => o.courses.forEach((c) => courses.set(c.code, c.name)));
  const safe = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const say = (text, values) => text.replace(/\{(\w+)\}/g, (_, name) => values[name]);
  const number = (n) => n.toLocaleString(document.documentElement.lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const mean = (list) => list.reduce((sum, c) => sum + c.mean, 0) / list.length;
  box.innerHTML = `<div class="without-courses" role="group" aria-label="${safe(words.label)}">${[...courses].sort().map(([code, name]) => `<button type="button" aria-pressed="false" data-course="${safe(code)}" title="${safe(name)}">${safe(code)}</button>`).join("")}</div><p class="without-said" role="status"></p><ul></ul>`;
  const said = box.querySelector(".without-said"), list = box.querySelector("ul");

  function draw() {
    const lost = [], thin = [], most = Math.max(...outcomes.map((o) => o.courses.length), 1);
    list.innerHTML = outcomes.map((o) => {
      const left = o.courses.filter((c) => !gone.has(c.code)), hit = left.length < o.courses.length;
      if (hit && !left.length) lost.push(o.code);
      if (hit && left.length === 1) thin.push(o.code);
      const text = !o.courses.length ? words.never : !left.length ? words.none : left.length === 1 ? say(words.one, { course: left[0].code }) : hit ? say(words.left, { n: left.length, all: o.courses.length }) : say(words.now, { n: left.length });
      const moved = hit && left.length ? `, ${say(words.mean, { a: number(mean(o.courses)), b: number(mean(left)) })}` : "";
      const bars = o.courses.map((c) => `<i class="${gone.has(c.code) ? "gone" : c.mean < target ? "low" : ""}" title="${safe(c.code)} ${number(c.mean)}"></i>`).join("");
      return `<li class="${hit ? "hit" : ""}"><strong>${safe(o.code)} <span>${safe(o.name)}</span></strong><span class="bars" style="--most:${most}" aria-hidden="true">${bars}</span><span class="${left.length < 2 ? "is-missing" : ""}">${safe(text + moved)}</span></li>`;
    }).join("");
    said.textContent = !gone.size ? words.all : [lost.length && say(words.lost, { codes: lost.join(", ") }), thin.length && say(words.thin, { codes: thin.join(", ") })].filter(Boolean).join(" ") || words.fine;
  }
  box.addEventListener("click", (event) => {
    const b = event.target.closest("[data-course]");
    if (!b) return;
    if (!gone.delete(b.dataset.course)) gone.add(b.dataset.course);
    b.setAttribute("aria-pressed", gone.has(b.dataset.course));
    draw();
  });
  draw();
})();
