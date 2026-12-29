// Reads one photo of an exam's cover page and puts its row in the table: the phone (scan_cover.js)
// and a picture dropped on the calendar (drop.js) do the same thing.
"use strict";
window.coverReader = (() => {
  const LONGEST = 2000;
  // A small grey picture of one mark, so the instructor can compare on the computer.
  function cut(canvas, box) {
    if (!box) return "";
    const [l, t, r, b] = box, pad = 10, w = r - l + 2 * pad, h = b - t + 2 * pad;
    if (w <= 2 * pad || h <= 2 * pad) return "";
    for (let height = 44; height > 12; height -= 8) {
      const c = document.createElement("canvas");
      c.height = height; c.width = Math.min(120, Math.round(height * w / h));
      const ctx = c.getContext("2d");
      ctx.filter = "grayscale(1)";
      ctx.drawImage(canvas, l - pad, t - pad, w, h, 0, 0, c.width, c.height);
      const url = c.toDataURL("image/png");
      if (url.length <= 6000) return url;
    }
    return "";
  }

  async function draw(file) {
    const picture = await createImageBitmap(file), scale = Math.min(1, LONGEST / Math.max(picture.width, picture.height)), canvas = document.createElement("canvas");
    canvas.width = Math.round(picture.width * scale); canvas.height = Math.round(picture.height * scale);
    canvas.getContext("2d").drawImage(picture, 0, 0, canvas.width, canvas.height);
    return canvas;
  }

  const post = (url, body, csrf) => fetch(url, {
    method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify(body),
  });

  // {found} or {error}. `seen` hears what was read before the row is in the table.
  async function send(canvas, urls, csrf, seen = () => {}) {
    try {
      const reply = await post(urls.read, { photo: canvas.toDataURL("image/jpeg", 0.85), width: canvas.width, height: canvas.height }, csrf);
      const found = await reply.json();
      if (!reply.ok) return { error: found.error || "failed" };
      seen(found);
      const sent = await post(urls.post, {
        student: found.number, name: found.name, scores: found.parts.map((p) => p.mark), total: found.total,
        confidence: [...found.parts.map((p) => p.confidence), 0.99], crops: found.parts.map((p) => cut(canvas, p.box)),
      }, csrf);
      return sent.ok ? { found, already: (await sent.json()).already } : { error: "failed" };
    } catch { return { error: "failed" }; }
  }
  return { draw, send };
})();
