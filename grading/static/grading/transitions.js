// Moving between pages (in <head>, before the first paint). The browser fades one
// page into the next (@view-transition in aculator.css); here a link can also say
// which piece of text travels with it:
//
//   <a href="…" data-morph=".code" data-to="h1 .code">
//
// data-morph is looked up in the link's section, data-to on the next page.
// Browsers without cross-page transitions just open the page.
"use strict";
{
  const NAME = "morph";
  const store = {
    take(key) { try { const v = sessionStorage.getItem(key); sessionStorage.removeItem(key); return v; } catch { return null; } },
    put(key, value) { try { sessionStorage.setItem(key, value); } catch { /* private window: no travel */ } },
  };
  let link = null;
  document.addEventListener("click", (event) => { link = event.target.closest?.("a[data-morph]"); }, true);

  addEventListener("pageswap", (event) => {
    if (!event.viewTransition) return;
    const canvas = document.querySelector("canvas.calculator");
    if (canvas?.calculator) store.put("calculator", canvas.calculator.picture());
    if (!link || event.activation?.entry?.url !== link.href) return;
    const source = link.dataset.morph === "self" ? link : link.closest("section").querySelector(link.dataset.morph);
    source.style.viewTransitionName = NAME;
    store.put(NAME, link.dataset.to);
    event.viewTransition.finished.finally(() => { source.style.viewTransitionName = ""; });
  });

  addEventListener("pagereveal", (event) => {
    const to = store.take(NAME), picture = store.take("calculator");
    const transition = event.viewTransition;
    if (!transition) return;
    // The browser holds clicks back while it fades; whoever is already working does not wait for it.
    const skip = () => transition.skipTransition();
    transition.ready.catch(() => {});
    for (const type of ["keydown", "pointerdown"]) {
      addEventListener(type, skip, { capture: true, once: true });
      transition.finished.finally(() => removeEventListener(type, skip, { capture: true }));
    }
    // The last picture of the calculator stands in until this page has drawn its own.
    const canvas = document.querySelector("canvas.calculator");
    if (canvas && picture && !canvas.dataset.solo && !canvas.calculator) canvas.style.backgroundImage = `url(${picture})`;
    const target = to && document.querySelector(to);
    if (!target) return;
    target.style.viewTransitionName = NAME;
    transition.finished.finally(() => { target.style.viewTransitionName = ""; });
  });

  // The sign-in page says goodbye to whoever has just signed out.
  addEventListener("submit", (event) => { if (event.target.matches("[data-bye]")) store.put("bye", "1"); });

  // A button that saves or reads says so while the answer is on its way.
  addEventListener("submit", (event) => {
    const button = event.submitter;
    if (event.defaultPrevented || !button?.dataset.busy) return;
    button.dataset.was = button.textContent;
    button.textContent = button.dataset.busy;
    document.querySelector("canvas.calculator")?.calculator?.act(button.dataset.act || "wait");
  });
  addEventListener("pageshow", () => document.querySelectorAll("button[data-was]").forEach((button) => {
    button.textContent = button.dataset.was;
    delete button.dataset.was;
  }));
}
