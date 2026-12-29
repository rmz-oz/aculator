// Signing in takes one field at a time; the calculator looks away from the password, and has a joke for
// every way it can go: shown, in capitals, forgotten, wrong, right. Meanwhile the
// characters say hello, show what they have for the season, and answer questions (ask.js). Questions are not sent anywhere.
// Without JavaScript both fields are simply there.
"use strict";
{
  const canvas = document.querySelector("canvas.calculator"), says = document.getElementById("says"), answer = document.getElementById("answer");
  const form = document.getElementById("signin");
  const calculator = () => canvas.calculator, link = document.getElementById("ask-link");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  // The bubble grows to the size of what they say.
  const talk = document.querySelector(".talk");
  const grow = (change) => {
    const before = talk.offsetHeight;
    change();
    const now = talk.offsetHeight;
    if (!still && now !== before) talk.animate({ height: [`${before}px`, `${now}px`] }, { duration: 240, easing: "cubic-bezier(0.3, 0, 0.1, 1)" });
  };
  let writing;
  const plain = (line) => { clearInterval(writing); if (says.textContent === line) return; grow(() => { says.classList.remove("thinking"); says.textContent = line; link.hidden = true; }); };
  const [name, secret] = form.querySelectorAll(".step");
  const username = name.querySelector("input"), password = secret.querySelector("input");
  const who = document.getElementById("signin-who");

  // ayse.yilmaz@... is Ayse.
  const called = () => { const first = username.value.trim().split(/[@.]/)[0]; return first.charAt(0).toLocaleUpperCase(document.documentElement.lang) + first.slice(1); };
  const show = (step, focus = true) => {
    form.dataset.step = step;
    name.hidden = step !== "name";
    secret.hidden = step !== "password";
    who.textContent = username.value;
    if (focus) (step === "name" ? username : password).focus();
  };
  show(form.dataset.step, form.dataset.step === "password" || matchMedia("(hover: hover)").matches);

  form.addEventListener("submit", (event) => {
    if (form.dataset.step === "name") {
      event.preventDefault();
      const typed = username.value.trim(), mail = document.getElementById("by-email");
      const demo = (form.dataset.demo || "").split(" ").includes(typed.split("@")[0].toLowerCase());
      if (mail && !demo && /^\S+@\S+\.\S+$/.test(typed)) { mail.elements.email.value = typed; mail.submit(); }
      else if (typed) show("password");
      else username.focus();
      return;
    }
    event.preventDefault();
    if (!password.value) password.focus();
    else enter();
  });
  // The answer comes without leaving the page, so that they can take their hats off, or blame each other.
  // Anything unexpected is sent the plain way.
  async function welcome() {
    if (!calculator() || still) return;
    pause(60000);
    calculator().mood("");
    calculator().act("welcome");
    await new Promise((done) => setTimeout(done, 1300));
  }
  addEventListener("pageshow", (event) => { if (event.persisted) sending = false; });
  let sending = false, tries = form.querySelector(".problems") ? 1 : 0;
  async function enter() {
    if (sending) return;
    sending = true;
    clearTimeout(wondering);
    const response = await fetch(form.action, { method: "POST", body: new FormData(form), redirect: "manual" }).catch(() => null);
    if (response?.type === "opaqueredirect") {
      await welcome();
      location.assign(form.elements.next.value || form.dataset.home);
      return;
    }
    const problem = response?.ok && new DOMParser().parseFromString(await response.text(), "text/html").querySelector("#signin .problems");
    if (!problem) { form.submit(); return; }
    sending = false;
    form.querySelector(".problems")?.remove();
    form.prepend(problem);
    password.value = "";
    hide();
    password.focus();
    fail();
  }
  function fail() {
    tries += 1;
    pause(12000);
    plain(says.dataset.again);
    calculator()?.mood("");
    calculator()?.act(tries % 3 ? "blame" : "tea");
    wonder(16000);
  }
  document.getElementById("signin-back").addEventListener("click", () => { form.querySelector(".problems")?.remove(); show("name"); });
  // One joke per visit to the password, the next one the next time.
  const JOKES = ["peek", "ask", "curtain"];
  let caps = false, wondering;
  const joke = () => { let next = 0; try { next = Number(localStorage.getItem("signin-joke")) || 0; localStorage.setItem("signin-joke", (next + 1) % JOKES.length); } catch { next = Math.floor(Math.random() * JOKES.length); } return JOKES[next % JOKES.length]; };
  let turn = "";
  const lookAway = () => {
    if (sending) return;
    pause(12000);
    calculator()?.echo("");
    const mood = password.type === "text" ? "back" : caps ? "caps" : "away";
    if (mood === "away" && !turn) turn = joke();
    calculator()?.mood(mood, turn);
    plain(mood === "caps" ? says.dataset.caps : says.dataset.password.replace("NAME", called()));
    wonder();
  };
  // Nothing typed for a while: did you forget it?
  function wonder(ms = 10000) {
    clearTimeout(wondering);
    wondering = setTimeout(() => {
      if (password.value || document.activeElement !== password || !calculator() || still) return;
      calculator().mood("");
      calculator().act("forgot");
      wondering = setTimeout(() => { if (!password.value && document.activeElement === password) lookAway(); clearTimeout(wondering); }, 4500);
    }, ms);
  }
  password.addEventListener("focus", () => { if (!form.querySelector(".problems") || password.value) lookAway(); });
  password.addEventListener("input", lookAway);
  for (const type of ["keydown", "keyup"]) password.addEventListener(type, (event) => {
    const on = event.getModifierState?.("CapsLock") ?? false;
    if (on !== caps) { caps = on; lookAway(); }
  });
  username.addEventListener("input", () => { pause(); calculator()?.mood(""); calculator()?.echo(username.value.slice(-9)); plain(says.dataset.reading); });
  password.addEventListener("blur", () => { turn = ""; clearTimeout(wondering); if (!sending) calculator()?.mood(""); });

  // Hello, the countdown, the sled, the box, then sleep. It waits while somebody types and goes on after.
  let left = form.querySelector(".problems") ? ["nap"] : ["greet", "countdown", "sled", "gift", "nap"], waiting;
  // Somebody has just signed out (transitions.js): goodbye instead of hello.
  let bye = false;
  try { bye = sessionStorage.getItem("bye") === "1"; sessionStorage.removeItem("bye"); } catch { /* private window: hello again */ }
  if (bye) { left = ["bye", ...left.slice(1)]; plain(says.dataset.bye); }
  function pause(ms = 7000) {
    clearTimeout(waiting);
    calculator()?.play([]);
    waiting = setTimeout(() => calculator()?.play(left), ms);
  }
  canvas.addEventListener("act", ({ detail }) => { left = left.slice(left.indexOf(detail) + 1); if (says.dataset[detail]) plain(says.dataset[detail]); });
  if (tries) canvas.addEventListener("ready", () => { tries = 0; fail(); }, { once: true });
  if (calculator()) calculator().play(left);
  else canvas.addEventListener("ready", () => { if (left.length > 1) calculator().play(left); else pause(9000); }, { once: true });

  const reveal = form.querySelector(".reveal");
  const hide = (hidden = true) => { password.type = hidden ? "password" : "text"; reveal.setAttribute("aria-pressed", !hidden); };
  reveal.addEventListener("pointerdown", (event) => { if (document.activeElement === password) event.preventDefault(); });  // the field keeps the cursor
  reveal.addEventListener("click", () => { hide(password.type === "text"); password.focus(); lookAway(); });

  const ask = document.getElementById("ask"), text = document.getElementById("ask-text");
  let asked = 0;
  // The words appear one by one; a screen reader hears the answer once, whole.
  const say = (line, url = "", aloud = true) => {
    clearInterval(writing);
    if (aloud) answer.textContent = line;
    if (url) link.href = url;
    const words = line.split(" ").map((word) => Object.assign(document.createElement("span"), { textContent: word, className: still ? "" : "soon" }));
    grow(() => { says.classList.remove("thinking"); says.replaceChildren(...words.flatMap((word) => [word, " "])); link.hidden = !url; });
    let count = 0;
    const step = () => { if (count < words.length) words[count++].className = ""; else clearInterval(writing); };
    step();
    writing = setInterval(step, 55);
  };
  const reply = ({ id = "", text: line, show: display, tone, act, link: url }, aloud) => {
    pause(6000 + line.length * 60);
    calculator()?.mood("");
    // They jump for an answer they have, not for bad news or a shrug.
    calculator()?.act(act || (tone === "low" || id.startsWith("unknown") ? "" : "found"));
    if (act !== "nap") calculator()?.type({ text: display, tone, hop: tone === "good" });
    say(line, url, aloud);
  };
  let bank;
  const load = () => (bank ??= fetch(ask.dataset.bank).then((response) => { if (!response.ok) throw new Error(response.status); return response.json(); }).then((data) => answerer(data, document.documentElement.lang)).catch(() => { bank = undefined; return null; }));
  text.addEventListener("focus", load);
  async function put(typed, aloud = true) {
    const turnOf = ++asked;
    if (!typed) return;
    text.value = "";
    pause(9000);
    clearInterval(writing);
    calculator()?.mood("");
    calculator()?.act("signs");
    grow(() => { says.textContent = says.dataset.thinking; says.classList.add("thinking"); link.hidden = true; });
    const [find] = await Promise.all([load(), new Promise((done) => setTimeout(done, still ? 0 : 2100))]);
    if (turnOf !== asked) return;
    const found = find?.(typed);
    if (found) reply(found, aloud);
    else say(says.dataset.unknown);
  }
  ask.addEventListener("submit", (event) => { event.preventDefault(); put(text.value.trim()); });
  ask.hidden = false;

  // They show how it works: a question types itself, they answer it, then it is the visitor's turn.
  // The first touch or key ends it for good; Send in the middle of a line asks that line.
  const SHOWN = ["what-po", "joke", "how-calculated", "who-sees"];
  let own = false, line = "", turnShown = 0;
  const pass = async (ms) => { for (let gone = 0; gone < ms && !own; gone += 100) { await new Promise((done) => setTimeout(done, 100)); if (document.hidden) gone -= 100; } };
  const takeOver = (event) => {
    if (own || event.target.closest?.(".masthead")) return;  // the night and language keys are not an answer
    own = true;
    if (line) text.value = event.target.closest?.("#ask .send") ? line : "";
    if (says.classList.contains("thinking")) { asked++; plain(says.dataset.greet); }
  };
  for (const type of ["pointerdown", "keydown"]) addEventListener(type, takeOver, { capture: true });
  async function demonstrate() {
    const data = await fetch(ask.dataset.bank).then((response) => response.json()).catch(() => null);
    if (!data) return;
    await pass(2600);
    for (const id of SHOWN) {
      if (own) return;
      line = data.answers.find((entry) => entry.id === id)[document.documentElement.lang].ask;
      for (let i = 1; i <= line.length && !own; i++) { text.value = line.slice(0, i); await new Promise((done) => setTimeout(done, 48)); }
      await pass(500);
      if (own) return;
      const typed = line;
      line = "";
      put(typed, false);  // a screen reader hears only what was asked by hand
      await pass(11000);
      if (own) return;
      turnShown = Date.now();
      text.placeholder = says.dataset.turn;
      await pass(7000);
    }
  }
  if (!still && !form.querySelector(".problems")) demonstrate();

  // The empty field shows what can be asked, one question after another.
  const EXAMPLES = ["what-po", "how-calculated", "target", "who-sees", "makeup", "forgot-password", "joke"];
  (window.requestIdleCallback || setTimeout)(async () => {
    const response = await fetch(ask.dataset.bank).catch(() => null);
    if (!response?.ok) return;
    const { answers } = await response.json(), language = document.documentElement.lang;
    const lines = EXAMPLES.map((id) => answers.find((entry) => entry.id === id)?.[language]?.ask).filter(Boolean);
    let shown = 0;
    if (!still) setInterval(() => { if (!text.value && !document.hidden && Date.now() - turnShown > 7000) text.placeholder = lines[shown = (shown + 1) % lines.length]; }, 5000);
  });
}
