// Phone side of reading cover sheets (decision 0014). The camera frame stays
// here: find the two QR codes of the strip, straighten the strip with a
// homography from their outer corners, read every box with Digits, and send
// only the numbers and small crops of the boxes.
"use strict";
{
  const cfg = JSON.parse(document.getElementById("scan-phone").textContent);
  const S = cfg.strings;
  const video = document.getElementById("video");
  const overlay = document.getElementById("overlay");
  const status = document.getElementById("status");
  const done = document.getElementById("done");
  const startButton = document.getElementById("start");
  const photo = document.getElementById("photo");
  const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
  const frame = document.createElement("canvas");
  const fctx = frame.getContext("2d", { willReadFrequently: true });
  const modelReady = Digits.load(cfg.model);
  const queue = [];
  let lastStudent = null, seenStudent = null, seenCount = 0, emptyFrames = 0, busy = false, running = false;

  const say = (text, tone) => { status.textContent = text; status.dataset.tone = tone || ""; };
  say(S.looking);

  // Least squares homography (mm -> px) from four or more point pairs, with
  // both point sets normalised first so the equations stay well conditioned.
  function normaliser(points) {
    const n = points.length;
    const mx = points.reduce((a, p) => a + p[0], 0) / n, my = points.reduce((a, p) => a + p[1], 0) / n;
    const d = points.reduce((a, p) => a + Math.hypot(p[0] - mx, p[1] - my), 0) / n || 1;
    const k = Math.SQRT2 / d;
    return { apply: ([x, y]) => [(x - mx) * k, (y - my) * k], undo: ([x, y]) => [x / k + mx, y / k + my] };
  }

  function homography(src, dst) {
    const ns = normaliser(src), nd = normaliser(dst);
    const M = Array.from({ length: 8 }, () => new Array(9).fill(0));
    for (let i = 0; i < src.length; i++) {
      const [x, y] = ns.apply(src[i]), [u, v] = nd.apply(dst[i]);
      for (const [row, rhs] of [[[x, y, 1, 0, 0, 0, -u * x, -u * y], u], [[0, 0, 0, x, y, 1, -v * x, -v * y], v]]) {
        for (let r = 0; r < 8; r++) {
          for (let c = 0; c < 8; c++) M[r][c] += row[r] * row[c];
          M[r][8] += row[r] * rhs;
        }
      }
    }
    for (let c = 0; c < 8; c++) {
      let p = c;
      for (let r = c + 1; r < 8; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      [M[c], M[p]] = [M[p], M[c]];
      if (Math.abs(M[c][c]) < 1e-12) return null;
      for (let r = 0; r < 8; r++) {
        if (r === c) continue;
        const f = M[r][c] / M[c][c];
        for (let k = c; k < 9; k++) M[r][k] -= f * M[c][k];
      }
    }
    const h = M.map((row, i) => row[8] / row[i]);
    return (point) => {
      const [x, y] = ns.apply(point);
      const w = h[6] * x + h[7] * y + 1;
      return nd.undo([(h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w]);
    };
  }

  // The centres of a code's three finder squares, in mm on the strip and in px.
  function finderPairs(code, [qx, qy, size]) {
    const modules = 17 + 4 * code.version, m = size / modules, c = 3.5 * m;
    const l = code.location;
    return [
      [[qx + c, qy + c], l.topLeftFinderPattern],
      [[qx + size - c, qy + c], l.topRightFinderPattern],
      [[qx + c, qy + size - c], l.bottomLeftFinderPattern],
    ].map(([mm, px]) => [mm, [px.x, px.y]]);
  }

  function parse(text) {
    if (!text || !text.startsWith(cfg.any_prefix)) return { kind: "foreign" };
    if (!text.startsWith(cfg.prefix)) return { kind: "other" };
    const [side, ...rest] = text.slice(cfg.prefix.length).split(":");
    return { kind: "ours", side, student: rest.join(":") };
  }

  // Two QR codes in one frame confuse the decoder, so look in each half: left
  // and right, then top and bottom for a sheet held sideways. Corners come
  // back in the whole frame's pixels.
  function decodeIn(image, x0, y0, w, h) {
    const part = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y++) part.set(image.data.subarray(((y0 + y) * image.width + x0) * 4, ((y0 + y) * image.width + x0 + w) * 4), y * w * 4);
    const code = jsQR(part, w, h, { inversionAttempts: "dontInvert" });
    if (!code) return null;
    const shift = (p) => ({ x: p.x + x0, y: p.y + y0 });
    const l = code.location;
    return { data: code.data, version: code.version, location: {
      topLeftCorner: shift(l.topLeftCorner), topRightCorner: shift(l.topRightCorner),
      bottomLeftCorner: shift(l.bottomLeftCorner), bottomRightCorner: shift(l.bottomRightCorner),
      topLeftFinderPattern: shift(l.topLeftFinderPattern), topRightFinderPattern: shift(l.topRightFinderPattern),
      bottomLeftFinderPattern: shift(l.bottomLeftFinderPattern),
    } };
  }

  function findCodes(image) {
    const W = image.width, H = image.height, cut = 0.58;
    const splits = [
      [[0, 0, Math.round(W * cut), H], [Math.round(W * (1 - cut)), 0, W - Math.round(W * (1 - cut)), H]],
      [[0, 0, W, Math.round(H * cut)], [0, Math.round(H * (1 - cut)), W, H - Math.round(H * (1 - cut))]],
    ];
    let best = [];
    for (const halves of splits) {
      const found = halves.map((r) => decodeIn(image, ...r)).filter(Boolean);
      const unique = found.filter((c, i) => found.findIndex((d) => d.data === c.data) === i);
      if (unique.length === 2) return unique;
      if (unique.length > best.length) best = unique;
    }
    if (!best.length) {
      const whole = decodeIn(image, 0, 0, W, H);
      if (whole) best = [whole];
    }
    return best;
  }

  function grey(image) {
    const g = new Float32Array(image.width * image.height);
    const d = image.data;
    for (let i = 0, j = 0; i < g.length; i++, j += 4) g[i] = 0.299 * d[j] + 0.587 * d[j + 1] + 0.114 * d[j + 2];
    return g;
  }

  function sampler(g, w, h) {
    return (x, y) => {
      if (x < 0 || y < 0 || x >= w - 1 || y >= h - 1) return 255;
      const x0 = x | 0, y0 = y | 0, fx = x - x0, fy = y - y0, i = y0 * w + x0;
      return g[i] * (1 - fx) * (1 - fy) + g[i + 1] * fx * (1 - fy) + g[i + w] * (1 - fx) * fy + g[i + w + 1] * fx * fy;
    };
  }

  // The inside of a box (inset past its printed border), sampled at 4 px per mm.
  function boxPatch(H, at, [bx, by, bw, bh]) {
    const inset = 0.6, ppm = 4;
    const w = Math.round((bw - 2 * inset) * ppm), h = Math.round((bh - 2 * inset) * ppm);
    const patch = new Float32Array(w * h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const [u, v] = H([bx + inset + (x + 0.5) / ppm, by + inset + (y + 0.5) / ppm]);
      patch[y * w + x] = at(u, v);
    }
    return { patch, w, h };
  }

  // A small picture of a whole group of boxes for the computer's table.
  function cropOf(H, at, boxes) {
    const first = boxes[0], last = boxes[boxes.length - 1];
    const x0 = first[0] - 0.5, y0 = first[1] - 0.5, x1 = last[0] + last[2] + 0.5, y1 = last[1] + last[3] + 0.5;
    const ppm = 3, w = Math.round((x1 - x0) * ppm), h = Math.round((y1 - y0) * ppm);
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    const ctx = c.getContext("2d"), img = ctx.createImageData(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const [u, v] = H([x0 + x / ppm, y0 + y / ppm]);
      const val = at(u, v), i = (y * w + x) * 4;
      img.data[i] = img.data[i + 1] = img.data[i + 2] = val; img.data[i + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    return c.toDataURL("image/png");
  }

  function readGroup(H, at, boxes) {
    const digits = boxes.map((b) => { const { patch, w, h } = boxPatch(H, at, b); return Digits.read(patch, w, h); });
    const written = digits.filter((d) => !d.blank);
    const p = Math.min(...digits.map((d) => d.p));
    if (!written.length) return { value: null, p };
    // A single digit in the left box of two ("7 _") is still 7, but worth a look.
    const leftOnly = boxes.length === 2 && digits[1].blank && !digits[0].blank;
    const value = Number(written.map((d) => d.digit).join(""));
    return { value, p: leftOnly ? Math.min(p, 0.7) : p };
  }

  function readSheet(image, codes) {
    const parsed = codes.map((c) => ({ ...parse(c.data), code: c }));
    const ours = parsed.filter((c) => c.kind === "ours");
    if (!ours.length) return { message: parsed.some((c) => c.kind === "other") ? S.other_exam : S.not_ours };
    const left = ours.find((c) => c.side === "L"), right = ours.find((c) => c.side === "R");
    if (left && right && left.student !== right.student) return { message: S.two_sheets };
    if (!left || !right) return { message: S.one_code, partial: ours };
    if (!(left.student in cfg.students)) return { message: S.not_enrolled };
    const [qL, qR] = cfg.layout.qr;
    const pairs = [...finderPairs(left.code, qL), ...finderPairs(right.code, qR)];
    const H = homography(pairs.map((p) => p[0]), pairs.map((p) => p[1]));
    if (!H) return { message: S.one_code };
    const at = sampler(grey(image), image.width, image.height);
    const scores = [], confidence = [], crops = [];
    let total = null;
    for (const group of cfg.layout.groups) {
      const r = readGroup(H, at, group.boxes);
      crops.push(cropOf(H, at, group.boxes));
      confidence.push(Number(r.p.toFixed(3)));
      if (group.total) total = r.value; else scores.push(r.value);
    }
    return { student: left.student, scores, confidence, total, crops, H };
  }

  function drawOverlay(result) {
    const ctx = overlay.getContext("2d");
    overlay.width = video.clientWidth; overlay.height = video.clientHeight;
    ctx.clearRect(0, 0, overlay.width, overlay.height);
    if (!result || !result.H || !video.videoWidth) return;
    const k = overlay.width / frame.width;
    ctx.strokeStyle = "#1a7f37"; ctx.lineWidth = 2;
    for (const g of cfg.layout.groups) for (const [x, y, w, h] of g.boxes) {
      const pts = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]].map((p) => result.H(p).map((v) => v * k));
      ctx.beginPath(); ctx.moveTo(...pts[0]); pts.slice(1).forEach((p) => ctx.lineTo(...p)); ctx.closePath(); ctx.stroke();
    }
  }

  function beep() {
    try {
      navigator.vibrate?.(80);
      const a = new AudioContext(), o = a.createOscillator();
      o.frequency.value = 880; o.connect(a.destination); o.start(); o.stop(a.currentTime + 0.08);
    } catch (e) { /* sound is a nicety */ }
  }

  function show(result) {
    const sum = result.scores.reduce((a, s) => a + (s || 0), 0);
    const unsure = result.confidence.slice(0, -1).map((p, i) => (p < 0.9 ? `Q${i + 1}` : null)).filter(Boolean);
    const li = document.createElement("li");
    const name = cfg.students[result.student] || "";
    li.textContent = `${result.student} ${name}: ${result.scores.map((s) => (s === null ? "_" : s)).join(" ")} = ${sum}`
      + (result.total !== null && result.total !== sum ? `, ${S.total_differs} (${result.total})` : "")
      + (unsure.length ? `, ${S.check} ${unsure.join(" ")}` : "");
    li.dataset.state = "sending";
    done.prepend(li);
    return li;
  }

  async function send(item) {
    try {
      const response = await fetch(cfg.post, {
        method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
        body: JSON.stringify(item.body), credentials: "same-origin",
      });
      if (response.status === 404) { item.li.dataset.state = "failed"; item.li.append(` ${S.not_enrolled}`); return true; }
      if (!response.ok) throw new Error(response.status);
      const answer = await response.json();
      if (answer.already) { item.li.dataset.state = "kept"; item.li.append(`, ${S.kept}`); } else item.li.dataset.state = "sent";
      return true;
    } catch (e) {
      item.li.dataset.state = "retry";
      return false;
    }
  }

  async function flush() {
    while (queue.length) {
      if (!(await send(queue[0]))) { setTimeout(flush, 3000); return; }
      queue.shift();
    }
  }

  function accept(result) {
    lastStudent = result.student;
    const { student, scores, confidence, total, crops } = result;
    const li = show(result);
    queue.push({ li, body: { student, scores, confidence, total, crops } });
    flush();
    beep();
    say(`${S.read}: ${student} ${cfg.students[student] || ""}`, "ok");
  }

  function grab(source, width, height) {
    const scale = Math.min(1, 1600 / Math.max(width, height));
    frame.width = Math.round(width * scale); frame.height = Math.round(height * scale);
    fctx.drawImage(source, 0, 0, frame.width, frame.height);
    return fctx.getImageData(0, 0, frame.width, frame.height);
  }

  async function tick() {
    if (!running) return;
    if (!busy && video.readyState >= 2) {
      busy = true;
      try {
        await modelReady;
        const image = grab(video, video.videoWidth, video.videoHeight);
        const codes = findCodes(image);
        if (!codes.length) {
          // After about two seconds with no sheet in view, the last sheet may be shown again.
          if (++emptyFrames > 5) lastStudent = null;
          seenStudent = null; seenCount = 0; say(S.looking); drawOverlay(null);
        } else {
          emptyFrames = 0;
          const result = readSheet(image, codes);
          drawOverlay(result);
          if (result.message) { say(result.message, "warn"); seenStudent = null; }
          else if (result.student === lastStudent) say(S.same, "ok");
          else {
            // Read on the second frame in a row with this sheet: the hand has stopped moving.
            seenCount = result.student === seenStudent ? seenCount + 1 : 1;
            seenStudent = result.student;
            if (seenCount >= 2) accept(result);
          }
        }
      } finally { busy = false; }
    }
    setTimeout(tick, 350);
  }

  startButton.addEventListener("click", async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false,
      });
      video.srcObject = stream;
      await video.play();
      try { await navigator.wakeLock?.request("screen"); } catch (e) { /* not everywhere */ }
      startButton.hidden = true;
      running = true;
      tick();
    } catch (e) {
      say(S.no_camera, "warn");
    }
  });

  photo.addEventListener("change", async () => {
    const file = photo.files[0];
    if (!file) return;
    await modelReady;
    const bitmap = await createImageBitmap(file);
    const image = grab(bitmap, bitmap.width, bitmap.height);
    const codes = findCodes(image);
    const result = codes.length ? readSheet(image, codes) : { message: S.photo_none };
    if (result.message) say(result.message, "warn");
    else { lastStudent = null; accept(result); }
    photo.value = "";
  });

  // Tests and the synthetic sheet check call this with an image, no camera needed.
  window.scanImage = async (source) => {
    await modelReady;
    const image = grab(source, source.width, source.height);
    const codes = findCodes(image);
    const result = codes.length ? readSheet(image, codes) : { message: S.photo_none };
    if (!result.message) { lastStudent = null; accept(result); }
    return result.message ? { message: result.message } : { student: result.student, scores: result.scores, total: result.total, confidence: result.confidence };
  };
}
