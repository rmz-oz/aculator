// The calculator shows what the typed points add up to.
"use strict";
{
  const input = document.getElementById("questions");
  const canvas = document.querySelector("canvas.calculator");
  let timer = 0;
  const show = () => {
    if (!canvas.calculator) { if (!canvas.hidden) timer = setTimeout(show, 200); return; }  // still loading
    const sum = (input.value.match(/\d+/g) || []).reduce((total, n) => total + Number(n), 0);
    canvas.calculator.type({ text: String(sum), tone: "good" });
  };
  input.addEventListener("input", () => { canvas.calculator?.act(""); clearTimeout(timer); timer = setTimeout(show, 450); });
  show();
}
