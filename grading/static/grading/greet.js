// Ada waves and shows the greeting where no other script speaks for her.
"use strict";
(() => {
  const canvas = document.querySelector("canvas[data-hello]");
  if (!canvas) return;
  const greet = () => {
    canvas.calculator.words(canvas.dataset.hello.toLocaleUpperCase(document.documentElement.lang));
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) canvas.calculator.act("invite");
  };
  if (canvas.calculator) greet(); else canvas.addEventListener("ready", greet, { once: true });
})();
