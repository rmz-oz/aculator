// The digit model of the scan page, run in the phone's browser (decision 0014).
// digits.json holds the weights of a small network trained on MNIST with photo
// augmentation (aculator_model/train.py): two 3x3 convolutions with max pooling,
// then two dense layers. A box's pixels never leave the phone.
"use strict";
window.Digits = (() => {
  const SOFTEN = 1.2;
  let weights = null;

  function unpack(entry) {
    const bytes = Uint8Array.from(atob(entry.data), (c) => c.charCodeAt(0));
    return { shape: entry.shape, data: new Float32Array(bytes.buffer) };
  }

  async function load(url) {
    const raw = await (await fetch(url)).json();
    weights = {};
    for (const [name, value] of Object.entries(raw)) {
      if (value && value.shape) weights[name] = unpack(value);
    }
  }

  // Same padding 3x3 convolution, then ReLU and 2x2 max pooling.
  function convBlock(input, size, w, b) {
    const [outC, inC] = w.shape;
    const half = size / 2;
    const out = new Float32Array(outC * half * half);
    const conv = new Float32Array(size * size);
    for (let o = 0; o < outC; o++) {
      conv.fill(b.data[o]);
      for (let i = 0; i < inC; i++) {
        const src = i * size * size;
        for (let ky = 0; ky < 3; ky++) {
          for (let kx = 0; kx < 3; kx++) {
            const k = w.data[((o * inC + i) * 3 + ky) * 3 + kx];
            if (k === 0) continue;
            for (let y = 0; y < size; y++) {
              const sy = y + ky - 1;
              if (sy < 0 || sy >= size) continue;
              for (let x = 0; x < size; x++) {
                const sx = x + kx - 1;
                if (sx < 0 || sx >= size) continue;
                conv[y * size + x] += k * input[src + sy * size + sx];
              }
            }
          }
        }
      }
      for (let y = 0; y < half; y++) {
        for (let x = 0; x < half; x++) {
          const a = conv[2 * y * size + 2 * x], c = conv[2 * y * size + 2 * x + 1];
          const d = conv[(2 * y + 1) * size + 2 * x], e = conv[(2 * y + 1) * size + 2 * x + 1];
          out[o * half * half + y * half + x] = Math.max(0, a, c, d, e);
        }
      }
    }
    return out;
  }

  function dense(input, w, b, relu) {
    const [outN, inN] = w.shape;
    const out = new Float32Array(outN);
    for (let o = 0; o < outN; o++) {
      let s = b.data[o];
      for (let i = 0; i < inN; i++) s += w.data[o * inN + i] * input[i];
      out[o] = relu ? Math.max(0, s) : s;
    }
    return out;
  }

  // image28: 784 values, ink 1 on paper 0, centred like MNIST.
  function classify(image28) {
    const x = new Float32Array(784);
    for (let i = 0; i < 784; i++) x[i] = (image28[i] - 0.1307) / 0.3081;
    let h = convBlock(x, 28, weights["c1.weight"], weights["c1.bias"]);
    h = convBlock(h, 14, weights["c2.weight"], weights["c2.bias"]);
    h = dense(h, weights["f1.weight"], weights["f1.bias"], true);
    const logits = dense(h, weights["f2.weight"], weights["f2.bias"], false);
    const top = Math.max(...logits);
    const softmax = (soft) => {
      const exp = Array.from(logits, (v) => Math.exp((v - top) / soft));
      const sum = exp.reduce((a, b) => a + b, 0);
      return exp.map((v) => v / sum);
    };
    const sharp = softmax(1);
    const best = sharp.indexOf(Math.max(...sharp));
    // probs is softened: the network is surer of itself than it is right, and
    // scan_decode.js weighs these against the written total.
    return { digit: best, p: sharp[best], probs: softmax(SOFTEN) };
  }

  function otsu(values) {
    const hist = new Array(256).fill(0);
    for (const v of values) hist[Math.max(0, Math.min(255, v | 0))]++;
    const total = values.length;
    let sum = 0;
    for (let i = 0; i < 256; i++) sum += i * hist[i];
    let sumB = 0, wB = 0, best = 0, threshold = 128;
    for (let t = 0; t < 256; t++) {
      wB += hist[t];
      if (!wB) continue;
      const wF = total - wB;
      if (!wF) break;
      sumB += t * hist[t];
      const mB = sumB / wB, mF = (sum - sumB) / wF;
      const between = wB * wF * (mB - mF) ** 2;
      if (between > best) { best = between; threshold = t; }
    }
    return threshold;
  }

  // patch: grey values 0 to 255 of the inside of one box, w by h.
  // Returns {digit, p} or {blank: true, p} when the box holds no writing.
  function read(patch, w, h) {
    const prepared = prepare(patch, w, h);
    return prepared.blank ? prepared : classify(prepared.image);
  }

  // The model's 28 by 28 input for a box, or {blank, p}. The fine tuning in
  // aculator_model calls this too, so it trains on what the phone sees.
  function prepare(patch, w, h) {
    const sorted = Array.from(patch).sort((a, b) => a - b);
    const dark = sorted[Math.floor(sorted.length * 0.03)], light = sorted[Math.floor(sorted.length * 0.9)];
    if (light - dark < 45) return { blank: true, p: 0.97 };
    const t = Math.min(otsu(patch), light - 30);
    const ink = new Float32Array(w * h);
    let count = 0;
    for (let i = 0; i < w * h; i++) {
      const v = Math.max(0, Math.min(1, (t - patch[i]) / Math.max(20, t - dark) + 0.35));
      ink[i] = patch[i] < t ? v : 0;
      if (patch[i] < t) count++;
    }
    // Printed box edges caught at the sides, and specks: connected pieces of ink
    // that are thin lines along an edge, or tiny, are not writing.
    const label = new Int32Array(w * h).fill(-1);
    for (let start = 0; start < w * h; start++) {
      if (!ink[start] || label[start] >= 0) continue;
      const stack = [start], members = [];
      label[start] = start;
      let x0 = w, y0 = h, x1 = -1, y1 = -1, edge = false;
      while (stack.length) {
        const i = stack.pop(), x = i % w, y = (i / w) | 0;
        members.push(i);
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
        if (x === 0 || y === 0 || x === w - 1 || y === h - 1) edge = true;
        for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
          const X = x + dx, Y = y + dy, j = Y * w + X;
          if (X >= 0 && Y >= 0 && X < w && Y < h && ink[j] && label[j] < 0) { label[j] = start; stack.push(j); }
        }
      }
      const bw = x1 - x0 + 1, bh = y1 - y0 + 1;
      const line = edge && ((bw <= 0.22 * w && bh >= 0.45 * h && (x0 <= 1 || x1 >= w - 2))
        || (bh <= 0.22 * h && bw >= 0.45 * w && (y0 <= 1 || y1 >= h - 2)));
      const speck = members.length < 0.012 * w * h;
      if (line || speck) for (const i of members) ink[i] = 0;
    }
    count = ink.reduce((a, v) => a + (v > 0 ? 1 : 0), 0);
    const ratio = count / (w * h);
    if (ratio < 0.025) return { blank: true, p: ratio < 0.012 ? 0.97 : 0.6 };
    let x0 = w, y0 = h, x1 = -1, y1 = -1;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (ink[y * w + x]) {
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    const bw = x1 - x0 + 1, bh = y1 - y0 + 1;
    const scale = 20 / Math.max(bw, bh);
    const tw = Math.max(1, Math.round(bw * scale)), th = Math.max(1, Math.round(bh * scale));
    const small = new Float32Array(tw * th);
    for (let y = 0; y < th; y++) for (let x = 0; x < tw; x++) {
      // Average the source pixels this target pixel covers.
      const sx0 = x0 + x / scale, sy0 = y0 + y / scale, sx1 = x0 + (x + 1) / scale, sy1 = y0 + (y + 1) / scale;
      let s = 0, n = 0;
      for (let sy = Math.floor(sy0); sy < Math.ceil(sy1); sy++) for (let sx = Math.floor(sx0); sx < Math.ceil(sx1); sx++) {
        if (sx >= 0 && sy >= 0 && sx < w && sy < h) { s += ink[sy * w + sx]; n++; }
      }
      small[y * tw + x] = n ? s / n : 0;
    }
    let mx = 0, my = 0, mass = 0;
    for (let y = 0; y < th; y++) for (let x = 0; x < tw; x++) { const v = small[y * tw + x]; mx += x * v; my += y * v; mass += v; }
    const ox = Math.round(14 - (mass ? mx / mass : tw / 2)), oy = Math.round(14 - (mass ? my / mass : th / 2));
    const image = new Float32Array(784);
    for (let y = 0; y < th; y++) for (let x = 0; x < tw; x++) {
      const X = x + ox, Y = y + oy;
      if (X >= 0 && Y >= 0 && X < 28 && Y < 28) image[Y * 28 + X] = Math.min(1, small[y * tw + x]);
    }
    return { image };
  }

  return { load, read, prepare, classify, ready: () => weights !== null };
})();
