// The questions one can ask Ada, each a small round key with its words beside it.
"use strict";
(() => {
  const icons = document.currentScript.dataset.icons;
  const safe = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  window.hintKey = (icon) => `<span class="key" aria-hidden="true"><svg class="icon"><use href="${safe(icons)}#${icon}"/></svg></span>`;
  window.hints = (texts, names = []) => texts.map((text, i) => `<button type="button" class="key-link hint" data-hint="${safe(text)}">${window.hintKey(names[i] || "ask")}${safe(text)}</button>`).join("");
})();
