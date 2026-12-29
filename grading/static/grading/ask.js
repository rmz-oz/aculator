// Picks an answer for what somebody typed: sums are worked out, the rest is looked up in answers.json.
// It forgives typos, missing Turkish letters and word endings. Nothing typed here leaves the browser.
"use strict";
window.answerer = (bank, language) => {
  const LETTERS = { ı: "i", ş: "s", ğ: "g", ü: "u", ö: "o", ç: "c", â: "a", î: "i", û: "u" };
  const plain = (text) => text.toLocaleLowerCase("tr").replace(/[ışğüöçâîû]/g, (c) => LETTERS[c]).normalize("NFD").replace(/\p{M}/gu, "");
  const SMALL = new Set("bir bu su o ve ile de da mi mu ki ne icin acaba peki lutfen bana siz sen biz ben the a an is are do does of to in for on it me my i you your we please can what".split(" "));
  const words = (text) => plain(text).replace(/['’]\p{L}*/gu, "").split(/[^\p{L}\p{N}]+/u).filter(Boolean);

  // How alike two words are, from 0 to 1.
  function distance(a, b) {
    let before = [], row = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) {
      const next = [i];
      for (let j = 1; j <= b.length; j++) {
        next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) next[j] = Math.min(next[j], before[j - 2] + 1);
      }
      before = row; row = next;
    }
    return row[b.length];
  }
  const memory = new Map();
  function alike(a, b) {
    if (a === b) return 1;
    const key = a < b ? `${a} ${b}` : `${b} ${a}`;
    if (memory.has(key)) return memory.get(key);
    const short = Math.min(a.length, b.length), long = Math.max(a.length, b.length);
    let same = 0, value = 0;
    while (same < short && a[same] === b[same]) same++;
    if (/\d/.test(a + b)) value = 0;
    else if (same >= 4 && same >= short - 1) value = 0.9;            // hesap, hesaplanıyor
    else if (short === 3 && same === 3 && long <= 6) value = 0.75;   // not, notum
    else if (short >= 4 && long - short <= 2) { const off = distance(a, b); value = off === 1 ? 0.8 : off === 2 && short >= 7 ? 0.65 : 0; }
    memory.set(key, value);
    return value;
  }

  const entries = bank.answers.map((entry) => ({ entry, not: (entry.not || []).map(plain), phrases: [entry.tr.ask, entry.en.ask, ...entry.also].map((phrase) => [...new Set(words(phrase))]).filter((list) => list.length) }));
  const seen = new Map();
  for (const { phrases } of entries) for (const word of new Set(phrases.flat())) seen.set(word, (seen.get(word) || 0) + 1);
  const weigh = (word) => (SMALL.has(word) ? 0.12 : 1) * Math.log(1 + entries.length / (seen.get(word) || 0.6));

  function score(typed, phrase) {
    let found = 0, all = 0, covered = 0, whole = 0;
    for (const word of typed) { const w = weigh(word); all += w; found += w * Math.max(...phrase.map((other) => alike(word, other))); }
    for (const word of phrase) { const w = weigh(word); whole += w; covered += w * Math.max(...typed.map((other) => alike(word, other))); }
    const [mine, theirs] = [found / all, covered / whole];
    return mine + theirs ? (2.2 * mine * theirs) / (1.2 * mine + theirs) : 0;  // what was typed matters a little more
  }

  // Sums: 12 x 7, 85'in yüzde 40'ı, (70+90)/2. Worked out here, never run as code.
  function sum(text) {
    let line = ` ${plain(text)} `.replace(/(\d)\s*['’]\s*\p{L}+/gu, "$1").replace(/(\d)\s*(?:n?[iu]n|s?[iu]|y?[iu]|d[ea]n?)(?=\s)/g, "$1");
    line = line.replace(/(\d+(?:[.,]\d+)?)\s*(?:yuzde|%)\s*(\d+(?:[.,]\d+)?)/g, "($1*$2/100)").replace(/(?:yuzde|%)\s*(\d+(?:[.,]\d+)?)/g, "($1/100)").replace(/(\d+(?:[.,]\d+)?)\s*(?:%|percent)\s*(?:of)?/g, "($1/100)*");
    line = line.replace(/\b(arti|plus)\b/g, "+").replace(/\b(eksi|minus)\b/g, "-").replace(/\b(carpi|kere|times)\b|×|(?<=\d\s*)x(?=\s*\d)/g, "*").replace(/\b(bolu|divided by)\b|÷/g, "/").replace(/(\d),(\d)/g, "$1.$2");
    line = line.replace(/\b(kac|eder|ediyor|yapar|nedir|ne|what|is|how|much|sonucu|hesapla|calculate|bana|mi)\b|[=?!]/g, " ");
    if (!/^[\d\s.+\-*/()]+$/.test(line) || !/\d\s*\)?\s*[+\-*/]\s*\(?\s*\d/.test(line)) return null;
    const tokens = line.match(/\d+(?:\.\d+)?|[+\-*/()]/g);
    let at = 0;
    const atom = () => {
      const token = tokens[at++];
      if (token === "-") return -atom();
      if (token === "(") { const value = level(); if (tokens[at++] !== ")") throw new Error("bracket"); return value; }
      if (!/^\d/.test(token ?? "")) throw new Error("number");
      return Number(token);
    };
    const product = () => { let value = atom(); while (tokens[at] === "*" || tokens[at] === "/") value = tokens[at++] === "*" ? value * atom() : value / atom(); return value; };
    const level = () => { let value = product(); while (tokens[at] === "+" || tokens[at] === "-") value = tokens[at++] === "+" ? value + product() : value - product(); return value; };
    try { const value = level(); return at === tokens.length ? value : null; } catch { return null; }
  }

  // Never the same line twice in a row.
  const last = new Map();
  const pick = (key, list) => {
    const fresh = list.length > 1 ? list.filter((line) => line !== last.get(key)) : list, line = fresh[Math.floor(Math.random() * fresh.length)];
    last.set(key, line);
    return line;
  };
  const SHAPES = [
    ["howmany", /\b(kac|kacta|ne kadar|how many|how much|how old)\b/], ["who", /\b(kim|kimin|kime|kimler|kimdir|who|whose)\b/], ["where", /\b(nere\p{L}*|hangi yer|where)\b/u],
    ["when", /\b(ne zaman|saat|hangi gun|when|what time)\b/], ["why", /\b(neden|niye|nicin|why)\b/], ["how", /\b(nasil|how)\b/],
    ["opinion", /\b(sence|sizce|en iyi|en guzel|daha iyi|onerir\p{L}*|do you think|best|better|favou?rite|recommend)\b/u], ["yesno", /\b(mi|mu|misin|musun|misiniz|musunuz|miyim|miyiz|var mi)\b|^(is|are|do|does|can|will|did|should)\b/],
  ];

  return (text) => {
    const typed = [...new Set(words(text))], value = sum(text);
    if (value !== null) {
      if (!Number.isFinite(value)) return { id: "sum", text: bank.sums.zero[language], show: "Error", tone: "low", act: "" };
      const shown = new Intl.NumberFormat(language, { maximumFractionDigits: 4 }).format(value);
      return { id: "sum", text: pick("sum", bank.sums.done.map((line) => line[language])).replace("SUM", shown), show: shown.slice(0, 9), tone: "good", act: "" };
    }
    if (!typed.length) return null;
    const ranked = entries.filter(({ not }) => !not.some((word) => typed.some((other) => alike(word, other) >= 0.8)))  // another department's head is not this one
      .map(({ entry, phrases }) => ({ entry, score: Math.max(...phrases.map((phrase) => score(typed, phrase))) })).sort((a, b) => b.score - a.score);
    const [best] = ranked;
    if (best.score >= 0.54) {
      const { id, show, tone, act = "", link = "" } = best.entry, answer = best.entry[language].answer;
      return { id, score: best.score, text: Array.isArray(answer) ? pick(id, answer) : answer, show, tone, act, link };
    }
    const shape = SHAPES.find(([, form]) => form.test(plain(text)))?.[0] || "any";
    return { id: `unknown-${shape}`, score: best.score, near: best.entry.id, text: pick(shape, bank.unknown[shape].map((line) => line[language])), show: "?", tone: "plain", act: "" };
  };
};
