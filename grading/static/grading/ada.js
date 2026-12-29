// Ada on every page. She stands in the corner; where she already stands with a bubble, the field goes under it; a page
// with a field of its own keeps it. What was said goes along to the next page in this tab. And for every field there is
// a message to the people who make aculator, drafted by Ada or begun by hand: nothing is sent before "Send" is pressed.
"use strict";
window.ada = (() => {
  const box = document.querySelector(".ada");
  if (!box) return { memory: () => [], remember() {}, draft() {} };
  const words = JSON.parse(document.getElementById("ada-words").textContent), key = `aculator-ada-${box.dataset.user}`;
  const safe = (text) => String(text ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const token = box.querySelector("[name=csrfmiddlewaretoken]").value, calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const memory = () => { try { return JSON.parse(sessionStorage.getItem(key) || "[]"); } catch { return []; } };
  const remember = (pairs) => { try { sessionStorage.setItem(key, JSON.stringify(pairs.slice(-4))); } catch { /* private window */ } };
  const post = (url, values) => {
    const body = new FormData();
    Object.entries({ ...values, csrfmiddlewaretoken: token }).forEach(([name, value]) => body.append(name, value));
    return fetch(url, { method: "POST", body, headers: { Accept: "application/json" } }).then((r) => (r.headers.get("content-type")?.includes("json") ? r.json() : {})).catch(() => ({}));
  };
  document.addEventListener("submit", (event) => { if (event.target.matches("[data-bye]")) sessionStorage.removeItem(key); });

  // The message, under the field it belongs to.
  function draft(message, form) {
    if (!box.dataset.mail || !message) return;
    form.parentElement.querySelector(".ada-mail")?.remove();
    const mail = document.createElement("form");
    mail.className = "ada-mail";
    mail.innerHTML = `<h3>${safe(words.title)}</h3><label>${safe(words.subject)}<input type="text" name="subject" maxlength="120" autocomplete="off" value="${safe(message.subject)}"></label><label>${safe(words.body)}<textarea name="body" rows="6" maxlength="3000" required>${safe(message.body)}</textarea></label><p>${safe(words.adds)}</p><p class="wrong" role="alert"></p><div><button type="submit" class="action">${safe(words.send)}</button><button type="button" class="action quiet" data-no>${safe(words.no)}</button></div>`;
    form.after(mail);
    const link = form.parentElement.querySelector(".ada-write"), close = () => { mail.remove(); if (link) link.hidden = false; };
    if (link) link.hidden = true;
    mail.scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" });
    mail.querySelector("[data-no]").addEventListener("click", () => { close(); (form.hidden ? link : form.elements.question)?.focus(); });
    mail.addEventListener("submit", async (event) => {
      event.preventDefault();
      event.stopPropagation();
      const send = mail.querySelector("[type=submit]");
      if (send.disabled) return;
      send.disabled = true;
      send.textContent = words.sending;
      mail.querySelector(".wrong").textContent = "";
      const answer = await post(box.dataset.mail, { subject: mail.elements.subject.value, body: mail.elements.body.value, at: location.pathname + location.search });
      if (answer.ok) { mail.innerHTML = `<p class="sent" role="status" tabindex="-1">${safe(words.sent)}</p>`; mail.firstChild.focus({ preventScroll: true }); if (link) link.hidden = false; return; }
      send.disabled = false;
      send.textContent = words.send;
      mail.querySelector(".wrong").textContent = answer.problem || words.not_sent;
    });
    return mail;
  }
  function writable(form) {
    if (!box.dataset.mail) return;
    const link = document.createElement("button");
    link.type = "button";
    link.className = "key-link hint ada-write";
    link.innerHTML = `${window.hintKey("send")}${safe(words.write)}`;
    form.parentNode.append(link);
    link.addEventListener("click", () => draft({ subject: "", body: "" }, form)?.elements.body.focus());
  }

  const theirs = [...document.querySelectorAll(".skills-ask")].filter((form) => !box.contains(form));
  theirs.forEach(writable);
  if (theirs.length) { box.replaceChildren(); return { memory, remember, draft }; }

  // Pages without a field: under Ada's bubble where she stands already, else in the corner.
  const form = box.querySelector(".skills-ask"), field = form.elements.question, desk = document.querySelector(".desk .desk-talk");
  const place = desk || box.querySelector(".ada-panel"), bubble = place.querySelector(".bubble"), next = place.querySelector(".talk-next");
  const open = box.querySelector(".ada-open"), panel = box.querySelector(".ada-panel");
  let canvas = document.querySelector(".desk .calculator"), turn = 0, history = memory(), said = null;
  if (desk) { desk.append(form); panel.remove(); open.remove(); }
  else {
    box.hidden = false;
    document.body.classList.add("has-ada");
    canvas = Object.assign(document.createElement("canvas"), { className: "calculator" });
    canvas.setAttribute("aria-hidden", "true");
    Object.assign(canvas.dataset, { solo: "big", dress: "none" });
    try { canvas.style.backgroundImage = `url(${sessionStorage.getItem("aculator-ada-face") || ""})`; } catch { /* private window */ }
    open.append(canvas);
    canvas.addEventListener("ready", () => {
      canvas.calculator.words(words.display, "plain");
      setTimeout(() => { try { if (panel.hidden) sessionStorage.setItem("aculator-ada-face", canvas.calculator.picture()); } catch { /* no room */ } }, 1500);
    }, { once: true });
    addEventListener("DOMContentLoaded", () => {
      if (document.querySelector('script[src*="grading/calculator"]')) return;
      for (const src of [box.dataset.three, box.dataset.calculator]) document.body.append(Object.assign(document.createElement("script"), { src, async: false }));
    });
  }
  writable(form);
  const put = (text) => canvas.calculator?.words(text, "plain"), act = (name) => canvas.calculator?.act(name);
  const speak = (html, buttons = "") => { turn += 1; bubble.innerHTML = html; next.innerHTML = buttons; };
  const button = (data, label, quiet) => `<button type="button" class="action${quiet ? " quiet" : ""}" ${data}>${safe(label)}</button>`;
  const first = [bubble.innerHTML, next.innerHTML];
  function home() {
    if (desk) { [bubble.innerHTML, next.innerHTML] = first; turn += 1; return; }
    speak(`<h2>${safe("claude" in box.dataset ? words.hello : words.only_mail)}</h2>`, "claude" in box.dataset ? window.hints(words.hints, words.hint_icons) : "");
  }
  function show(question, answer) {
    said = answer;
    const change = (c, i) => (c.do === "open" ? `<a class="action" href="${safe(c.url)}">${safe(c.label)}</a>` : c.do === "upload" ? `<a class="action" href="${safe(box.dataset.home)}">${safe(c.label)}</a>` : button(`data-change="${i}"`, c.label));
    speak(`<p class="sr-only">${safe(words.you)}: ${safe(question)}</p><p class="answer">${safe(answer.text)}</p>`, (answer.changes || []).map(change).join("") + button("data-back", words.back, true));
  }
  async function ask(question) {
    field.value = "";
    speak(`<p class="thinking">${safe(words.thinking)}</p>`);
    put(words.hmm);
    act("signs");
    const now = turn, answer = await post(box.dataset.ask, { question, history: JSON.stringify(history), at: location.pathname + location.search });
    if (now !== turn) return;
    act("");
    if (!answer.text) { put(words.display); speak(`<p class="answer">${safe(words.failed)}</p>`, button("data-back", words.back, true)); return; }
    history = [...history, [question, answer.text]].slice(-4);
    remember(history);
    show(question, answer);
    put(answer.says || words.here);
    draft(answer.message, form);
  }
  form.addEventListener("submit", (event) => { event.preventDefault(); const q = field.value.trim(); if (q) ask(q); });
  next.addEventListener("click", async (event) => {
    const b = event.target.closest("button");
    if (!b) return;
    if (b.dataset.hint) ask(b.dataset.hint);
    else if ("back" in b.dataset) { home(); put(words.display); field.focus({ preventScroll: true }); }
    else if (b.dataset.change) {
      b.disabled = true;
      const now = turn, answer = await post(box.dataset.change, { token: said.changes[Number(b.dataset.change)].token });
      if (now !== turn) return;
      bubble.insertAdjacentHTML("beforeend", `<p>${safe(answer.board ? `${words.done} ${b.textContent}` : answer.problem || words.failed)}</p>`);
      if (answer.board) b.remove(); else b.disabled = false;
    }
  });
  if (desk) return { memory, remember, draft };

  function toggle(yes) {
    panel.hidden = !yes;
    open.setAttribute("aria-expanded", String(yes));
    if (!yes) { open.focus({ preventScroll: true }); return; }
    if (!bubble.innerHTML) { if (history.length) show(history.at(-1)[0], { text: history.at(-1)[1] }); else home(); }
    act("invite");
    (form.hidden ? panel.querySelector(".ada-write") : field)?.focus({ preventScroll: true });
  }
  open.addEventListener("click", () => toggle(panel.hidden));
  box.querySelector(".ada-close").addEventListener("click", () => toggle(false));
  box.addEventListener("keydown", (event) => { if (event.key === "Escape" && !panel.hidden) { event.stopPropagation(); toggle(false); } });
  return { memory, remember, draft };
})();
