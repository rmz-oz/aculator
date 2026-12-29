// Phone side of reading an exam's own cover pages: take a photo, let the server
// read it, cut the marks out of the photo here and send the row to the table.
// The next photo can be taken while the last one is still being read.
"use strict";
{
  const cfg = JSON.parse(document.getElementById("scan-cover").textContent);
  const S = cfg.strings;
  const photo = document.getElementById("photo"), list = document.getElementById("covers");
  const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
  const number = (n) => n.toLocaleString(document.documentElement.lang, { maximumFractionDigits: 2 });

  const line = (parent, tag, text, className) => {
    const el = document.createElement(tag);
    el.textContent = text;
    if (className) el.className = className;
    parent.append(el);
    return el;
  };

  function show(li, found) {
    li.replaceChildren();
    const sum = Math.round(found.parts.reduce((a, p) => a + (p.mark || 0), 0) * 100) / 100;
    line(li, "strong", [found.number, found.name].filter(Boolean).join(", ") + (found.number || found.name ? ": " : "") + `${number(sum)} / ${number(found.parts.reduce((a, p) => a + (p.max || 0), 0))}`);
    line(li, "span", found.parts.map((p) => `${p.part}: ${p.mark === null ? S.empty : number(p.mark)}`).join(", "));
    const look = found.parts.filter((p) => p.confidence < 0.9).map((p) => `${p.part}: ${p.mark === null ? S.empty
      : p.other ? S.or.replace("%(a)s", number(p.mark)).replace("%(b)s", p.other) : number(p.mark)}`);
    if (look.length) line(li, "span", `${S.check} ${look.join(", ")}`, "look");
    if (found.total !== null && found.total !== sum) line(li, "span", S.total_differs.replace("%(n)s", number(found.total)), "look");
    return line(li, "span", S.sending);
  }

  async function read(li, canvas) {
    li.replaceChildren();
    line(li, "span", S.reading);
    let state;
    const done = await coverReader.send(canvas, cfg, csrf, (found) => { state = show(li, found); });
    if (!done.error) { state.textContent = done.already ? S.kept : S.in_table; return; }
    li.replaceChildren();
    line(li, "span", S[done.error] || S.failed, "look");
    line(li, "button", S.again, "action quiet").addEventListener("click", () => read(li, canvas));
  }

  photo.addEventListener("change", async () => {
    const file = photo.files[0];
    if (!file) return;
    const li = document.createElement("li");
    list.prepend(li);
    line(li, "span", S.reading);
    try {
      const canvas = await coverReader.draw(file);
      photo.value = "";
      read(li, canvas);
    } catch (e) { li.replaceChildren(); line(li, "span", S.failed, "look"); photo.value = ""; }
  });
}
