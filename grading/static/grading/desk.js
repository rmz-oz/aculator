// The head of department's assistant: says what is below target, answers questions, and reads a
// document dropped on the page against the program outcomes. The words and numbers come from the server.
"use strict";
(() => {
  const box = document.querySelector(".desk");
  if (!box) return;
  const { words, below } = JSON.parse(document.getElementById("desk-data").textContent);
  const bubble = box.querySelector(".bubble"), next = box.querySelector(".talk-next"), form = box.querySelector("form"), field = form.elements.question, canvas = box.querySelector("canvas");
  const safe = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const csrf = form.elements.csrfmiddlewaretoken.value, plain = field.placeholder;
  let turn = 0, file = null, history = window.ada.memory(), shown = [words.hello, undefined];
  const put = (text, tone) => canvas.calculator?.words(text.toLocaleUpperCase(document.documentElement.lang), tone);
  const act = (name) => canvas.calculator?.act(name);
  const button = (data, label, quiet) => `<button type="button" class="action${quiet ? " quiet" : ""}" ${data}>${safe(label)}</button>`;

  function speak({ title = "", lines = [], html = "", asked = "", buttons = "", show, tone }) {
    turn += 1;
    bubble.innerHTML = (asked ? `<p class="sr-only">${safe(words.you)}: ${safe(asked)}</p>` : "") + (title ? `<h2>${safe(title)}</h2>` : "") + lines.map((l) => `<p${title ? "" : ' class="answer"'}>${safe(l)}</p>`).join("") + html;
    next.innerHTML = buttons;
    shown = [show, tone];
    put(show, tone);
  }
  function welcome(lead) {
    file = null;
    field.placeholder = plain;
    speak({ title: lead || words.hello, lines: [words.state], buttons: window.hints(words.hints, words.hint_icons), show: lead ? words.oops : words.display, tone: !lead && below ? "low" : undefined });
  }
  async function ask(wish, question) {
    const now = turn + 1, body = new FormData();
    const tall = box.offsetHeight;
    speak({ asked: question, html: `<p class="thinking">${safe(file ? words.looking : words.thinking)}</p>`, show: words.hmm });
    box.style.minHeight = `${tall}px`; // the buttons went away; the page below must not jump up
    if (box.getBoundingClientRect().top < 0) box.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    act("signs");
    try {
      if (file) body.append("file", fileDrop.isPicture(file) ? await fileDrop.asJpeg(file, box.dataset.picture, csrf) : file);
    } catch { if (now === turn) { act(""); welcome(words.no_picture); } return; }
    body.append("wish", wish); body.append("question", question); body.append("history", JSON.stringify(history)); body.append("csrfmiddlewaretoken", csrf);
    const answer = await fetch(box.dataset.look, { method: "POST", body, headers: { Accept: "application/json" } }).then((r) => r.json()).catch(() => ({}));
    if (now !== turn) return;
    act("");
    box.style.minHeight = "";
    if (!answer.text) { welcome(answer.problem || words.failed); return; }
    history = [...history, [question || words.looks.find(([key]) => key === wish)?.[1] || "", answer.text]].slice(-4);
    window.ada.remember(history);
    window.ada.draft(answer.message, form);
    speak({ asked: question, lines: answer.text.split("\n"), buttons: (answer.changes || []).map((c) => button(`data-token="${safe(c.token)}"`, c.label)).join("") + (file ? words.looks.filter(([key]) => key !== wish).map(([key, label]) => button(`data-look="${key}"`, label)).join("") : "") + button("data-home", words.back, true), show: answer.says || words.here });
    act("found");
  }
  // An action Ada worded: kept only by this press.
  async function keep(b) {
    b.disabled = true;
    const body = new FormData();
    body.append("token", b.dataset.token); body.append("csrfmiddlewaretoken", csrf);
    const answer = await fetch(box.dataset.change, { method: "POST", body, headers: { Accept: "application/json" } }).then((r) => r.json()).catch(() => ({}));
    if (!answer.board) { b.disabled = false; welcome(answer.problem || words.failed); return; }
    speak({ title: words.saved, buttons: button("data-see", words.see), show: words.got_it });
    act("found");
  }
  function receive(files) {
    if (files.length > 1) { welcome(words.one_file); return; }
    if (!fileDrop.isPicture(files[0]) && !fileDrop.isPdf(files[0])) { welcome(words.only_pictures); return; }
    speak({ title: words.what_with_it, lines: [files[0].name, words.not_kept], buttons: words.looks.map(([key, label]) => button(`data-look="${key}"`, label)).join("") + button("data-home", words.leave, true), show: words.got_it });
    file = files[0];
    field.placeholder = words.ask_file;
    box.scrollIntoView({ block: "nearest" });
    next.querySelector("button").focus({ preventScroll: true });
  }

  fileDrop.listen({ stage: canvas, words, receive, catching: (yes) => { if (yes) { put(words.drop_here); act("catch"); } else { put(...shown); act(""); } } });
  box.addEventListener("click", (event) => {
    const d = event.target.closest("button")?.dataset;
    if (!d) return;
    if ("choose" in d) fileDrop.choose(receive);
    else if (d.look) ask(d.look, "");
    else if (d.hint) ask("", d.hint);
    else if ("home" in d) welcome();
    else if (d.token) keep(event.target.closest("button"));
    else if ("see" in d) location.reload();
  });
  form.addEventListener("submit", (event) => { event.preventDefault(); const q = field.value.trim(); if (q) { field.value = ""; ask("", q); } });
  welcome();
  canvas.addEventListener("ready", () => put(...shown));
})();
