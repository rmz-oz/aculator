// Phone side of reading cover sheets (decisions 0014 and 0015). The camera frame
// stays here: find every strip in it by its two QR codes, straighten each strip
// with a homography, read its boxes with Digits, weigh them against the written
// total with ScanDecode, and send only the numbers and small crops of the boxes.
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
  const queue = [];
  // Sheets in view: student -> { key, best, frames, last (time seen), accepted }.
  const inView = new Map();
  const FORGET_MS = 2000;  // out of view this long, a sheet may be shown again
  let busy = false, running = false, audio = null;

  // zxing-cpp finds every code of a frame at once. If it cannot load, jsQR
  // still reads one sheet at a time.
  let findAll = null;
  const codesReady = (async () => {
    try {
      await ZXingWASM.prepareZXingModule({ overrides: { locateFile: () => cfg.wasm }, fireImmediately: true });
      const options = { formats: ["QRCode"], tryHarder: true, maxNumberOfSymbols: 255 };
      findAll = async (image) => (await ZXingWASM.readBarcodes(image, options))
        .filter((c) => c.isValid).map((c) => ({ data: c.text, corners: c.position }));
    } catch (e) { findAll = null; }
  })();
  const ready = Promise.all([Digits.load(cfg.model), codesReady]);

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

  // Points of a code in mm on the strip and in px: its four corners, or with
  // jsQR the centres of its three finder squares.
  function codePairs(code, [qx, qy, size]) {
    if (code.corners) {
      const { topLeft, topRight, bottomRight, bottomLeft } = code.corners;
      return [[[qx, qy], topLeft], [[qx + size, qy], topRight], [[qx + size, qy + size], bottomRight], [[qx, qy + size], bottomLeft]]
        .map(([mm, px]) => [mm, [px.x, px.y]]);
    }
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

  // Every box of the strip as the decoder wants it: digit probabilities and
  // the probability that it is empty.
  function readBox(H, at, box) {
    const { patch, w, h } = boxPatch(H, at, box);
    const d = Digits.read(patch, w, h);
    return d.blank ? { probs: new Array(10).fill(0.1), blank: d.p } : { probs: d.probs, blank: 0.003, digit: d.digit };
  }

  function readStrip(at, student, left, right) {
    const [qL, qR] = cfg.layout.qr;
    const pairs = [...codePairs(left, qL), ...codePairs(right, qR)];
    const H = homography(pairs.map((p) => p[0]), pairs.map((p) => p[1]));
    if (!H) return null;
    const groups = cfg.layout.groups.filter((g) => !g.total), last = cfg.layout.groups.find((g) => g.total);
    const boxes = groups.map((g) => g.boxes.map((b) => readBox(H, at, b)));
    const read = ScanDecode.decode(boxes, last.boxes.map((b) => readBox(H, at, b)), cfg.question_max);
    const confidence = read.questions.map((q, i) => {
      // A single digit in the left box of two ("7 _") is still 7, but worth a look.
      const [first, second] = boxes[i];
      return Number((first.digit !== undefined && second.digit === undefined ? Math.min(q.p, 0.7) : q.p).toFixed(3));
    });
    return {
      student, H, scores: read.questions.map((q) => q.value), total: read.total.value,
      confidence: [...confidence, Number(read.total.p.toFixed(3))],
      crops: () => cfg.layout.groups.map((g) => cropOf(H, at, g.boxes)),
    };
  }

  // Every strip in the frame. sheets: read, both codes in view. message: what to
  // say when there is none. half: strips with only one code in view.
  function readFrame(image, codes, skip) {
    const strips = new Map();
    let message = null;
    for (const code of codes) {
      const c = parse(code.data);
      if (c.kind !== "ours") { message = c.kind === "other" ? S.other_exam : message || S.not_ours; continue; }
      if (!(c.student in cfg.students)) { message = S.not_enrolled; continue; }
      if (!strips.has(c.student)) strips.set(c.student, {});
      strips.get(c.student)[c.side] = code;
    }
    const at = strips.size ? sampler(grey(image), image.width, image.height) : null;
    const sheets = [], known = [];
    let half = 0;
    for (const [student, { L, R }] of strips) {
      if (!L || !R) { half++; continue; }
      if (skip && skip(student)) { known.push(student); continue; }
      const sheet = readStrip(at, student, L, R);
      if (sheet) sheets.push(sheet);
    }
    if (!sheets.length && !known.length && half) message = S.one_code;
    return { sheets, known, half, message };
  }

  async function codesOf(image) {
    return findAll ? findAll(image) : findCodes(image);
  }

  function drawOverlay(sheets) {
    const ctx = overlay.getContext("2d");
    overlay.width = video.clientWidth; overlay.height = video.clientHeight;
    ctx.clearRect(0, 0, overlay.width, overlay.height);
    if (!sheets.length || !video.videoWidth) return;
    // The video is fitted inside the viewer, so its picture may leave a margin.
    const k = Math.min(overlay.width / frame.width, overlay.height / frame.height);
    const mx = (overlay.width - frame.width * k) / 2, my = (overlay.height - frame.height * k) / 2;
    ctx.strokeStyle = "#1a7f37"; ctx.lineWidth = 2;
    for (const { H } of sheets) for (const g of cfg.layout.groups) for (const [x, y, w, h] of g.boxes) {
      const pts = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]].map((p) => { const [u, v] = H(p); return [mx + u * k, my + v * k]; });
      ctx.beginPath(); ctx.moveTo(...pts[0]); pts.slice(1).forEach((p) => ctx.lineTo(...p)); ctx.closePath(); ctx.stroke();
    }
  }

  function beep() {
    try {
      navigator.vibrate?.(80);
      audio = audio || new AudioContext();  // Safari allows only a few per page
      const o = audio.createOscillator();
      o.frequency.value = 880; o.connect(audio.destination); o.start(); o.stop(audio.currentTime + 0.08);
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

  // One sender at a time, however many sheets a frame added.
  let sending = false;
  async function flush() {
    if (sending) return;
    sending = true;
    while (queue.length) {
      if (!(await send(queue[0]))) { sending = false; setTimeout(flush, 3000); return; }
      queue.shift();
    }
    sending = false;
  }

  function accept(sheets) {
    for (const sheet of sheets) {
      const { student, scores, confidence, total } = sheet;
      queue.push({ li: show(sheet), body: { student, scores, confidence, total, crops: sheet.crops() } });
    }
    flush();
    beep();
    const [first] = sheets;
    say(sheets.length > 1 ? S.read_many.replace("%(n)s", sheets.length)
      : `${S.read}: ${first.student} ${cfg.students[first.student] || ""}`, "ok");
  }

  function grab(source, width, height, limit) {
    const scale = Math.min(1, limit / Math.max(width, height));
    frame.width = Math.round(width * scale); frame.height = Math.round(height * scale);
    fctx.drawImage(source, 0, 0, frame.width, frame.height);
    return fctx.getImageData(0, 0, frame.width, frame.height);
  }

  // Take a sheet once two frames in a row read the same points: the hand has
  // stopped moving. After four frames that disagree, the surest reading goes in
  // and its marked cells ask for a look.
  function settled(sheet, now) {
    const sure = Math.min(...sheet.confidence), key = JSON.stringify([sheet.scores, sheet.total]);
    const seen = inView.get(sheet.student) || { frames: 0, best: null, sure: -1 };
    const same = seen.key === key;
    seen.frames++; seen.key = key; seen.last = now;
    if (sure > seen.sure) { seen.sure = sure; seen.best = { ...sheet, cropped: sheet.crops() }; }
    inView.set(sheet.student, seen);
    if (!same && seen.frames < 4) return null;
    seen.accepted = true;
    const best = same ? sheet : { ...seen.best, crops: () => seen.best.cropped };
    return best;
  }

  async function tick() {
    if (!running) return;
    if (!busy && video.readyState >= 2) {
      busy = true;
      try {
        await ready;
        const image = grab(video, video.videoWidth, video.videoHeight, 1920);
        const codes = await codesOf(image);
        const now = performance.now();
        for (const [student, seen] of inView) if (now - seen.last > FORGET_MS) inView.delete(student);
        const result = readFrame(image, codes, (student) => inView.get(student)?.accepted);
        for (const student of result.known) inView.get(student).last = now;
        drawOverlay(result.sheets);
        const taken = result.sheets.map((sheet) => settled(sheet, now)).filter(Boolean);
        if (taken.length) accept(taken);
        else if (!result.sheets.length) {
          if (result.known.length) say(S.same, "ok");
          else if (result.message) say(result.message, "warn");
          else say(S.looking);
        }
      } finally { busy = false; }
    }
    setTimeout(tick, 60);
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

  // One photo of many sheets: every strip whose two codes are in it.
  async function readPhoto(source, width, height) {
    await ready;
    const image = grab(source, width, height, 4096);
    const result = readFrame(image, await codesOf(image));
    if (result.sheets.length) accept(result.sheets);
    else say(result.message || S.photo_none, "warn");
    if (result.sheets.length && result.half) say(`${status.textContent} ${S.half.replace("%(n)s", result.half)}`, "warn");
    return result;
  }

  photo.addEventListener("change", async () => {
    const file = photo.files[0];
    if (!file) return;
    say(S.reading_photo);
    try {
      const bitmap = await createImageBitmap(file);
      await readPhoto(bitmap, bitmap.width, bitmap.height);
    } catch (e) { say(S.photo_none, "warn"); }
    photo.value = "";
  });

  // Tests and the synthetic sheet check call this with an image, no camera needed.
  window.scanImage = async (source) => {
    const { sheets, half, message } = await readPhoto(source, source.width, source.height);
    return { half, message, sheets: sheets.map(({ student, scores, total, confidence }) => ({ student, scores, total, confidence })) };
  };
}
