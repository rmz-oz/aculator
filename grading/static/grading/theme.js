// Light unless somebody chose the night; the choice stays in this browser. In <head>, before the first paint.
"use strict";
{
  const root = document.documentElement;
  const read = () => { try { return localStorage.getItem("theme"); } catch { return null; } };
  root.classList.toggle("dark", read() === "dark");
  // For drawings that cannot use var(): the colour as it is now.
  window.themeColor = (name) => getComputedStyle(root).getPropertyValue(`--${name}`).trim();
  addEventListener("DOMContentLoaded", () => {
    const button = document.querySelector(".theme-key"), menus = [...document.querySelectorAll("details.menu")];
    const mark = () => button?.setAttribute("aria-pressed", root.classList.contains("dark"));
    mark();
    button?.addEventListener("click", () => {
      const dark = root.classList.toggle("dark");
      try { localStorage.setItem("theme", dark ? "dark" : "light"); } catch { /* private window: until the next page */ }
      mark();
      dispatchEvent(new Event("theme"));
    });
    // One menu at a time; a click elsewhere or Escape closes it.
    menus.forEach((menu) => menu.addEventListener("toggle", () => { if (menu.open) menus.forEach((other) => { if (other !== menu) other.open = false; }); }));
    addEventListener("click", (event) => menus.forEach((menu) => { if (!menu.contains(event.target)) menu.open = false; }));
    addEventListener("keydown", (event) => {
      const open = event.key === "Escape" && menus.find((menu) => menu.open);
      if (open) { open.open = false; open.querySelector("summary").focus(); }
    });
  });
}
