// Files dropped on a page, or chosen with a button (a phone has nothing to drag). calendar.js and desk.js say what happens to them.
"use strict";
window.fileDrop = (() => {
  const isPicture = (file) => /^image\//.test(file.type) || /\.(heic|heif|png|jpe?g|webp)$/i.test(file.name);
  const isPdf = (file) => file.type === "application/pdf" || /\.pdf$/i.test(file.name);

  // Any picture as a canvas; an iPhone's HEIC goes over the server first where the browser cannot open it.
  async function canvasOf(file, url, csrf) {
    try { return await coverReader.draw(file); } catch { /* not a kind this browser knows */ }
    const body = new FormData();
    body.append("file", file);
    body.append("csrfmiddlewaretoken", csrf);
    const reply = await fetch(url, { method: "POST", body });
    if (!reply.ok) throw new Error(reply.status);
    return coverReader.draw(await reply.blob());
  }
  async function asJpeg(file, url, csrf) {
    const canvas = await canvasOf(file, url, csrf), blob = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.88));
    return new File([blob], `${file.name.replace(/\.\w+$/, "") || "photo"}.jpg`, { type: "image/jpeg" });
  }

  // While a file is over the page a veil covers it and only the calculator (stage) stands out; the words say what is
  // being carried. Let go, a sheet flies into its hands and then receive(files) is called. catching(true) and
  // catching(false) tell the page when it begins and ends. any: this page takes every kind of file.
  function listen({ stage, words, any = () => false, receive, catching }) {
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const holds = (event) => [...(event.dataTransfer?.types || [])].includes("Files");
    const veil = document.createElement("div");
    veil.className = "drop-veil";
    veil.setAttribute("aria-hidden", "true");
    veil.innerHTML = '<i class="drop-glow"></i><div class="drop-words"><b></b><span></span></div>';
    document.body.append(veil);
    let over = 0, on = false;
    const middle = () => { const box = stage.getBoundingClientRect(); return [box.x + box.width / 2, box.y + box.height / 2, box]; };
    const place = () => {
      const [x, y, box] = middle(), half = Math.min(190, innerWidth / 2 - 12);
      veil.style.setProperty("--x", `${x}px`); veil.style.setProperty("--y", `${y}px`);
      veil.style.setProperty("--left", `${Math.max(half + 12, Math.min(innerWidth - half - 12, x))}px`); veil.style.setProperty("--below", `${box.bottom + 26}px`);
    };
    const set = (yes, items = []) => {
      if (yes === on) return;
      on = yes;
      if (yes) {
        const box = stage.getBoundingClientRect();
        if (box.top < 0 || box.bottom + 130 > innerHeight) stage.scrollIntoView({ block: "center" });
        // Some systems do not tell the kind of an iPhone photo, so only a known wrong kind is refused.
        const files = [...items].filter((item) => item.kind === "file"), kind = files[0]?.type || "", wrong = !any() && files.some((f) => f.type && !/^image\/|pdf$/.test(f.type));
        const [big, small] = veil.querySelectorAll("b, span");
        big.textContent = wrong ? words.only_pictures : files.length > 1 ? words.drop_n.replace("{n}", files.length) : /^image\//.test(kind) ? words.drop_photo : /pdf$/.test(kind) ? words.drop_pdf : words.drop_here;
        small.textContent = wrong ? "" : words.drop_rest;
        veil.classList.toggle("wrong", wrong);
        place();
      }
      veil.classList.toggle("on", yes);
      stage.classList.toggle("over-veil", yes);
      catching(yes);
    };
    // The file as a sheet of paper, from the pointer into the calculator's hands. A picture shows on it.
    async function fly(files, x, y) {
      if (calm) return;
      const [toX, toY] = middle();
      await Promise.all(files.slice(0, 5).map((file, i) => {
        const sheet = document.createElement("i");
        sheet.className = "drop-sheet";
        const url = isPicture(file) && !/hei[cf]$/i.test(file.name) ? URL.createObjectURL(file) : "";
        if (url) sheet.style.backgroundImage = `url("${url}")`;
        document.body.append(sheet);
        const at = (px, py, size, turn) => `translate(${px}px, ${py}px) translate(-50%, -50%) scale(${size}) rotate(${turn}deg)`;
        return sheet.animate([
          { transform: at(x + i * 10, y + i * 6, 1, i * 5 - 4), opacity: 1 },
          { transform: at((x + toX) / 2, Math.min(y, toY) - 40, 0.9, 8), opacity: 1, offset: 0.55 },
          { transform: at(toX, toY, 0.22, -6), opacity: 0.9 },
        ], { duration: 560, delay: i * 70, easing: "cubic-bezier(0.45, 0, 0.35, 1)", fill: "both" }).finished.catch(() => {}).then(() => { sheet.remove(); if (url) URL.revokeObjectURL(url); });
      }));
    }
    addEventListener("dragenter", (event) => { if (holds(event)) { event.preventDefault(); over += 1; set(true, event.dataTransfer.items); } });
    addEventListener("dragover", (event) => {
      if (!holds(event)) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
      dispatchEvent(new PointerEvent("pointermove", { clientX: event.clientX, clientY: event.clientY }));  // the eyes follow the file
    });
    addEventListener("dragleave", (event) => { if (holds(event)) { over = Math.max(0, over - 1); if (!over) set(false); } });
    addEventListener("drop", async (event) => {
      if (!holds(event)) return;
      event.preventDefault();
      over = 0;
      const files = [...event.dataTransfer.files];
      if (files.length) await fly(files, event.clientX, event.clientY);
      set(false);
      if (files.length) receive(files);
    });
    addEventListener("resize", () => { if (on) place(); });
  }
  function choose(receive, any = false) {
    const input = document.createElement("input");
    input.type = "file";
    input.multiple = any;
    if (!any) input.accept = "image/*,.heic,application/pdf,.pdf";
    input.addEventListener("change", () => { if (input.files.length) receive([...input.files]); });
    input.click();
  }
  return { isPicture, isPdf, canvasOf, asJpeg, listen, choose };
})();
