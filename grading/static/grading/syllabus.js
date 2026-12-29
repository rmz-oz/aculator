// The pencils on a course's syllabus: one part turns into boxes to type in, and is saved in place.
"use strict";
(() => {
  const words = JSON.parse(document.getElementById("syllabus-words").textContent), data = JSON.parse(document.getElementById("syllabus-data").textContent);
  const canvas = document.querySelector(".calculator"), token = document.querySelector("[name=csrfmiddlewaretoken]").value;
  const safe = (text) => String(text ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const put = () => canvas?.calculator?.words(words.show, "plain");
  canvas?.addEventListener("ready", put, { once: true });
  put();
  const bin = `<button type="button" class="gicon" data-gone title="${safe(words.remove.replace("{what}", "")).trim()}" aria-label="${safe(words.remove.replace("{what}", "")).trim()}"><svg class="icon" aria-hidden="true"><use href="${safe(words.icons)}#bin"/></svg></button>`;
  const box = (name, value, label, more = "") => `<input name="${name}" value="${safe(value)}" aria-label="${safe(label)}" ${more}>`;
  const LINE = {
    weeks: (r, n) => `<b>${n}</b><textarea name="text" class="long" rows="1" maxlength="200" aria-label="${safe(words.topic)}">${safe(r.text)}</textarea>${box("date", r.date, words.day, 'type="date"')}`,
    grading: (r) => `${box("name", r.name, words.name, 'class="long" maxlength="100"')}${box("percent", r.percent, words.share, 'class="few" inputmode="decimal"')}${box("date", r.date, words.day, 'type="date"')}`,
    outcomes: (r) => `<b>${safe(r.code)}</b><textarea name="text" class="long" rows="2" maxlength="1000" aria-label="${safe(words.text)}">${safe(r.text)}</textarea>`,
    reading: (r) => `<textarea name="text" class="long" rows="2" maxlength="500" aria-label="${safe(words.text)}">${safe(r.text)}</textarea>`,
  };
  const line = (part, r, n) => `<div class="row" data-id="${Number(r.id) || 0}">${LINE[part](r, n)}${bin}</div>`;
  function edit(part) {
    const section = document.querySelector(`[data-part="${part}"]`), place = section.querySelector(".part"), before = place.innerHTML;
    if (section.querySelector(".syllabus-edit")) return;
    const rows = part === "reading" ? data.reading.map((text) => ({ text })) : data[part], blank = { id: 0, text: "", name: "", percent: "", date: "", code: "" };
    place.innerHTML = `<form class="syllabus-edit">${part === "objective" ? `<textarea name="text" class="long" rows="5" maxlength="3000" aria-label="${safe(words.text)}">${safe(data.objective)}</textarea>` : `<div class="rows syllabus-edit">${(rows.length ? rows : [blank]).map((r, i) => line(part, r, i + 1)).join("")}</div>`}<p class="wrong" role="alert"></p><div class="keys"><button class="action" type="submit">${safe(words.save)}</button>${part === "objective" ? "" : `<button class="action" type="button" data-more>${safe(words.add[part])}</button>`}<button class="action quiet" type="button" data-back>${safe(words.back)}</button><span class="sum"></span></div></form>`;
    const form = place.querySelector("form"), list = form.querySelector(".rows"), first = form.querySelector("input, textarea");
    const count = () => {
      if (part === "weeks") list.querySelectorAll("b").forEach((b, i) => { b.textContent = i + 1; });
      if (part === "grading") form.querySelector(".sum").textContent = words.together.replace("{n}", new Intl.NumberFormat(document.documentElement.lang, { maximumFractionDigits: 2 }).format([...form.querySelectorAll("[name=percent]")].reduce((a, i) => a + (Number(i.value.replace(",", ".")) || 0), 0)));
    };
    const close = () => { place.innerHTML = before; section.querySelector("[data-edit]").focus(); };
    count();
    first.focus({ preventScroll: true });
    section.scrollIntoView({ block: "nearest" });
    form.addEventListener("input", count);
    form.addEventListener("keydown", (event) => { if (event.key === "Escape") close(); });
    form.addEventListener("click", (event) => {
      const b = event.target.closest("button");
      if (!b) return;
      if ("back" in b.dataset) close();
      else if ("gone" in b.dataset) { const next = b.closest(".row").nextElementSibling || b.closest(".row").previousElementSibling; b.closest(".row").remove(); count(); (next?.querySelector("input, textarea") || form.querySelector("[data-more]")).focus(); }
      else if ("more" in b.dataset) { list.insertAdjacentHTML("beforeend", line(part, blank, list.children.length + 1)); count(); list.lastElementChild.querySelector("input, textarea").focus(); }
    });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const body = part === "objective" ? { part, text: form.elements.text.value } : { part, rows: [...list.children].map((row) => ({ id: Number(row.dataset.id), ...Object.fromEntries([...row.querySelectorAll("[name]")].map((i) => [i.name, i.value])) })) };
      const answer = await fetch(words.url, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": token, Accept: "application/json" }, body: JSON.stringify(body) }).then((r) => (r.headers.get("content-type")?.includes("json") ? r.json() : null)).catch(() => null);
      if (answer?.ok) { location.reload(); return; }
      form.querySelector(".wrong").textContent = answer?.problem || words.failed;
    });
  }
  document.addEventListener("click", (event) => { const b = event.target.closest("[data-edit]"); if (b) edit(b.dataset.edit); });
})();
