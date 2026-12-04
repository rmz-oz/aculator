// Command palette (#53): Ctrl+K or Cmd+K on any page, type a course, a
// student or a PO, arrows to choose, Enter to open. The server only returns
// what the user may open (grading/palette.py).
(() => {
  const dialog = document.querySelector("dialog.palette");
  if (!dialog) return;
  const input = dialog.querySelector("#palette-input");
  const list = dialog.querySelector("#palette-list");
  const empty = dialog.querySelector(".palette-empty");
  const status = dialog.querySelector("[role=status]");
  const text = (id) => dialog.querySelector(`#${id}`).innerHTML.trim();
  const countOne = text("palette-count-one");
  const countMany = text("palette-count");
  const failedText = text("palette-failed");
  const signedOutText = text("palette-signed-out");
  // On a Mac Ctrl+K deletes to the end of the line in text fields: Cmd+K there.
  const mac = /Mac|iPhone|iPad/.test(navigator.platform);
  let results = [];
  let active = -1;
  let timer = null;
  let asked = 0;
  // The search for what is in the box now, so Enter never opens an older result.
  let pending = Promise.resolve();
  if (mac) {
    const keys = dialog.querySelector("#palette-keys");
    keys.textContent = keys.textContent.replace("Ctrl K", "\u2318 K");
  }

  const open = () => {
    if (dialog.open) return;
    dialog.showModal();
    input.select();
  };

  const choose = (index) => {
    active = index;
    list.querySelectorAll("[role=option]").forEach((option, i) => {
      option.setAttribute("aria-selected", i === active ? "true" : "false");
    });
    if (active >= 0) {
      const option = list.children[active];
      input.setAttribute("aria-activedescendant", option.id);
      option.scrollIntoView({ block: "nearest" });
    } else {
      input.removeAttribute("aria-activedescendant");
    }
  };

  const show = (found, query) => {
    results = found;
    list.replaceChildren(...found.map((result, i) => {
      const option = document.createElement("li");
      option.id = `palette-option-${i}`;
      option.setAttribute("role", "option");
      const label = document.createElement("span");
      label.className = "label";
      label.textContent = result.label;
      const detail = document.createElement("span");
      detail.className = "detail";
      detail.textContent = result.detail;
      option.append(label, " ", detail);
      option.addEventListener("click", () => { window.location.href = result.url; });
      return option;
    }));
    input.setAttribute("aria-expanded", found.length ? "true" : "false");
    empty.hidden = Boolean(found.length) || !query;
    announce(query ? (found.length === 1 ? countOne : countMany).replace("COUNT", found.length) : "");
    choose(found.length ? 0 : -1);
  };

  // Cleared first, so the same count after a new query is read out again.
  const announce = (message) => {
    status.textContent = "";
    if (message) setTimeout(() => { status.textContent = message; }, 50);
  };

  const fail = (message) => {
    results = [];
    list.replaceChildren();
    input.setAttribute("aria-expanded", "false");
    choose(-1);
    empty.hidden = true;
    announce(message);
    status.classList.remove("sr-only");
  };

  const search = async () => {
    const query = input.value.trim();
    const ticket = ++asked;
    status.classList.add("sr-only");
    if (!query) { show([], ""); return; }
    let found;
    try {
      const response = await fetch(`${dialog.dataset.url}?q=${encodeURIComponent(query)}`, {
        headers: { Accept: "application/json" },
      });
      if (ticket !== asked) return;
      // An expired session is redirected to the sign in page. A server or
      // proxy error is HTML too, but says nothing about the session.
      if (response.redirected) { fail(signedOutText); return; }
      const json = (response.headers.get("Content-Type") || "").includes("application/json");
      if (!response.ok || !json) { fail(failedText); return; }
      found = (await response.json()).results;
    } catch {
      if (ticket === asked) fail(failedText);
      return;
    }
    // An older answer arriving late must not replace a newer one.
    if (ticket === asked) show(found, query);
  };

  const searchNow = () => {
    clearTimeout(timer);
    pending = search();
    return pending;
  };

  input.addEventListener("input", () => {
    clearTimeout(timer);
    // Until the new answer comes, Enter waits for it instead of opening an old result.
    pending = new Promise((resolve) => { timer = setTimeout(() => searchNow().then(resolve), 120); });
  });

  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" && results.length) {
      event.preventDefault();
      choose((active + 1) % results.length);
    } else if (event.key === "ArrowUp" && results.length) {
      event.preventDefault();
      choose((active - 1 + results.length) % results.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      const query = input.value;
      pending.then(() => {
        if (input.value === query && active >= 0) window.location.href = results[active].url;
      });
    }
  });

  document.addEventListener("keydown", (event) => {
    const modifier = mac ? event.metaKey && !event.ctrlKey : event.ctrlKey && !event.metaKey;
    // Not with Shift: Ctrl+Shift+K is the browser's console in Firefox.
    if (modifier && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "k") {
      event.preventDefault();
      open();
    }
  });
  document.querySelector(".palette-open")?.addEventListener("click", open);
  // A click on the backdrop closes it, like Esc; a click on the box's own padding does not.
  dialog.addEventListener("click", (event) => {
    if (event.target !== dialog) return;
    const box = dialog.getBoundingClientRect();
    const inside = event.clientX >= box.left && event.clientX <= box.right
      && event.clientY >= box.top && event.clientY <= box.bottom;
    if (!inside) dialog.close();
  });
})();
