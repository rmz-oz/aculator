// "How aculator works" (#56): Scrollama tells which step is in the middle of
// the screen; the figure lights the lines and numbers that step is about.
// Without this script the figure shows every number and the steps read as a list.
(() => {
  const how = document.querySelector(".how");
  if (!how || !window.scrollama) return;
  const order = how.dataset.steps.split(" ");
  const steps = [...how.querySelectorAll(".how-step")];
  const OFFSET = 0.55;
  let current = null;

  function show(step) {
    if (step === current) return;
    current = step;
    const reached = order.indexOf(step);
    how.querySelectorAll("[data-on]").forEach((el) => {
      el.classList.toggle("on", el.dataset.on.split(" ").includes(step));
    });
    how.querySelectorAll("[data-from]").forEach((el) => {
      el.classList.toggle("hidden", order.indexOf(el.dataset.from) > reached);
    });
    steps.forEach((el) => el.classList.toggle("is-active", el.dataset.step === step));
  }

  // The step whose top has passed the offset line; the first one above them all.
  // Enter and exit events miss a jump (Home, a scrollbar drag, a link), so this
  // also runs once scrolling stops.
  function sync() {
    const line = window.innerHeight * OFFSET;
    let step = order[0];
    for (const el of steps) {
      if (el.getBoundingClientRect().top <= line) step = el.dataset.step;
    }
    show(step);
  }

  how.classList.add("scrolly");
  sync();
  scrollama()
    .setup({ step: ".how-step", offset: OFFSET })
    .onStepEnter(({ element }) => show(element.dataset.step))
    .onStepExit(sync);
  let timer;
  window.addEventListener("scroll", () => {
    clearTimeout(timer);
    timer = setTimeout(sync, 120);
  }, { passive: true });
})();
