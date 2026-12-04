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
  const countText = dialog.querySelector("#palette-count").innerHTML;
  let results = [];
  let active = -1;
  let timer = null;
  let asked = 0;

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
    status.textContent = query ? countText.replace("COUNT", found.length) : "";
    choose(found.length ? 0 : -1);
  };

  const search = async () => {
    const query = input.value.trim();
    const ticket = ++asked;
    if (!query) { show([], ""); return; }
    const response = await fetch(`${dialog.dataset.url}?q=${encodeURIComponent(query)}`, {
      headers: { Accept: "application/json" },
    });
    // An older answer arriving late must not replace a newer one.
    if (ticket !== asked || !response.ok) return;
    show((await response.json()).results, query);
  };

  input.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(search, 120);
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
      if (active >= 0) window.location.href = results[active].url;
    }
  });

  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "k") {
      event.preventDefault();
      open();
    }
  });
  document.querySelector(".palette-open")?.addEventListener("click", open);
  // A click on the backdrop closes it, like Esc.
  dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
})();
