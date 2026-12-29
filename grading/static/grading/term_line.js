// A stop on the term's line shows its job below. Without this file each stop opens its import page.
"use strict";
{
  const line = document.querySelector(".term-line"), job = document.querySelector(".term-job");
  const canvas = job.querySelector(".calculator"), says = job.querySelector("h2");
  const phone = job.querySelector("[data-phone]"), file = job.querySelector("[data-file]");
  const choose = (stop) => {
    line.querySelector("[aria-current]")?.removeAttribute("aria-current");
    stop.setAttribute("aria-current", "true");
    says.textContent = stop.dataset.says;
    phone.hidden = !stop.dataset.phone;
    if (stop.dataset.phone) phone.href = stop.dataset.phone;
    file.href = stop.href;
    file.textContent = file.dataset[stop.dataset.marked ? "again" : "first"];
    canvas.calculator?.type({ text: stop.dataset.shows, tone: stop.dataset.marked ? "good" : "plain" });
    canvas.calculator?.act(stop.dataset.phone ? "scan" : "");
  };
  line.addEventListener("click", (event) => {
    const stop = event.target.closest("a");
    if (!stop || event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    choose(stop);
  });
  // On a narrow screen the line scrolls; the job's stop is in view from the start.
  const now = line.querySelector("[aria-current]");
  line.scrollLeft = now.parentElement.offsetLeft - line.clientWidth / 2;
}
