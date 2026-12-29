// A page in parts (Department, MÜDEK): one part at a time, and the dark key that slides under the chosen name.
"use strict";
(() => {
  const page = document.querySelector("[data-visit]");
  if (!page) return;
  const parts = [...page.querySelectorAll(":scope > section")], bar = page.querySelector(".switch"), links = [...bar.querySelectorAll("a")], thumb = document.createElement("i");
  thumb.className = "thumb";
  bar.prepend(thumb);
  bar.classList.add("slides");

  function slide(still) {
    const a = bar.querySelector("[aria-current]");
    if (still) thumb.style.transition = "none";
    Object.assign(thumb.style, { left: `${a.offsetLeft}px`, width: `${a.offsetWidth}px` });
    if (still) { thumb.getBoundingClientRect(); thumb.style.transition = ""; }
    bar.scrollLeft = a.offsetLeft - (bar.clientWidth - a.offsetWidth) / 2;
  }
  function open(first) {
    const goal = document.getElementById(decodeURIComponent(location.hash.slice(1))), part = goal?.closest("[data-visit] > section") || parts[0];
    parts.forEach((p) => { p.hidden = p !== part; });
    links.forEach((a) => (a.hash === `#${part.id}` ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")));
    slide(first);
    if (!goal) return;
    if (goal.matches("details")) goal.open = true;
    if (goal !== part) goal.scrollIntoView({ block: "start" });
    else if (!first && page.getBoundingClientRect().top < 0) page.scrollIntoView({ block: "start" });
  }
  addEventListener("hashchange", () => open());
  addEventListener("resize", () => slide(true));
  document.fonts?.ready.then(() => slide(true));
  open(true);
})();
