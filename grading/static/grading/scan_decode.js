// The written total is a checksum (decision 0015). The digit model gives every
// box a probability per digit; on its own it picks the likeliest digit of each
// box. The grader also wrote the total, so a reading whose questions add up to
// it is far more likely than one that does not. This works out, for every
// question, how likely each value is given all the boxes and the total.
//
// A grader who added wrong is not overruled: ADDS_UP leaves room for that, so
// clear digits stay as written and the board says the total differs.
"use strict";
(function (root) {
  const ADDS_UP = 0.97;    // how often a written total is the right sum
  const OVER_MAX = 0.02;   // points over a question's maximum are rare, not impossible
  const SMALL = 1e-5;

  // {value: probability} of a group of boxes; the key "" is an empty group.
  // A box is {probs: [10], blank: probability that it holds no writing}.
  function values(boxes, max) {
    let states = new Map([["", 1]]);
    for (const box of boxes) {
      const next = new Map();
      for (const [text, p] of states) {
        const add = (key, q) => { if (q > SMALL) next.set(key, (next.get(key) || 0) + q); };
        add(text, p * box.blank);
        for (let d = 0; d < 10; d++) add(text + d, p * (1 - box.blank) * box.probs[d]);
      }
      states = next;
    }
    const out = new Map();
    for (const [text, p] of states) {
      const key = text === "" ? "" : Number(text);
      const q = max !== undefined && key !== "" && key > max ? p * OVER_MAX : p;
      out.set(key, (out.get(key) || 0) + q);
    }
    let sum = 0;
    for (const p of out.values()) sum += p;
    for (const [key, p] of out) out.set(key, p / sum);
    return out;
  }

  const points = (key) => (key === "" ? 0 : key);
  function best(map) {
    let top = "", p = -1, sum = 0;
    for (const [key, q] of map) { sum += q; if (q > p) { p = q; top = key; } }
    return { value: top === "" ? null : top, p: sum ? p / sum : 0 };
  }

  // questions: one array of boxes per question; total: the total's boxes.
  function decode(questions, total, questionMax) {
    const q = questions.map((boxes, i) => values(boxes, questionMax[i]));
    const t = values(total);
    const size = 1 + q.reduce((a, m) => a + Math.max(0, ...[...m.keys()].map(points)), 0);
    // before[i][s]: probability that questions 0..i-1 add up to s; after likewise from the end.
    const step = (from, m) => {
      const to = new Float64Array(size);
      for (const [key, p] of m) { const v = points(key); for (let s = 0; s + v < size; s++) if (from[s]) to[s + v] += from[s] * p; }
      return to;
    };
    const start = new Float64Array(size); start[0] = 1;
    const before = [start], after = [start];
    for (const m of q) before.push(step(before[before.length - 1], m));
    for (const m of [...q].reverse()) after.unshift(step(after[0], m));
    // A wrong or missing total says nothing about the questions.
    const free = (1 - ADDS_UP) / 100;
    const empty = t.get("") || 0;
    const written = [...t].filter(([key]) => key !== "" && key < size);
    const outOfReach = [...t].filter(([key]) => key !== "" && key >= size).reduce((a, [, p]) => a + p, 0);
    const reachable = written.reduce((a, [, p]) => a + p, 0);
    const constant = empty * 0.01 + free * (reachable + outOfReach);

    const read = q.map((m, i) => {
      // What the other questions add up to; a value then has to make up the rest.
      const others = new Float64Array(size);
      for (let s = 0; s < size; s++) if (before[i][s]) {
        for (let r = 0; r + s < size; r++) others[s + r] += before[i][s] * after[i + 1][r];
      }
      const wanted = (v) => written.reduce((a, [T, p]) => a + (T >= v ? p * others[T - v] : 0), 0);
      const post = new Map();
      for (const [key, p] of m) post.set(key, p * (ADDS_UP * wanted(points(key)) + constant));
      return best(post);
    });
    const all = before[q.length];
    const post = new Map();
    for (const [key, p] of t) post.set(key, key === "" ? p * 0.01 : p * (ADDS_UP * (all[key] || 0) + free));
    return { questions: read, total: best(post) };
  }

  const api = { decode, values };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.ScanDecode = api;
})(this);
