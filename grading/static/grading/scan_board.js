// Computer side of reading cover sheets (decision 0014): the table fills in
// as the phone reads, marked cells are the ones to look at, a typed cell is
// saved at once, and the sums go to the import preview as a CSV file.
"use strict";
{
  const cfg = JSON.parse(document.getElementById("scan-board").textContent);
  const S = cfg.strings;
  const body = document.querySelector("#scan-table tbody");
  const summary = document.getElementById("scan-summary");
  const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
  let rows = [], editing = false, signature = "";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const sum = (r) => r.scores.reduce((a, s) => a + (s || 0), 0);

  function flags(r, i) {
    const out = [];
    const edited = r.edited.includes(i);
    if (r.scores[i] === null) out.push(S.empty);
    else if (r.scores[i] > cfg.question_max[i]) out.push(S.over);
    if (!edited && r.confidence[i] < cfg.confident) out.push(S.check);
    return out;
  }

  function render() {
    let toCheck = 0;
    body.innerHTML = rows.map((r) => {
      const cells = r.scores.map((s, i) => {
        const f = flags(r, i);
        toCheck += f.length ? 1 : 0;
        const crop = r.crops[i] ? `<img src="${esc(r.crops[i])}" alt="">` : "";
        return `<td class="${f.length ? "flag" : ""}${r.edited.includes(i) ? " edited" : ""}" title="${esc(f.join(", "))}">`
          + `<input inputmode="numeric" aria-label="${esc(r.student)} Q${i + 1}" data-student="${esc(r.student)}" data-q="${i}" value="${s === null ? "" : s}">${crop}</td>`;
      }).join("");
      const total = sum(r);
      const differs = r.total !== null && r.total !== total;
      const totalCrop = r.crops[r.scores.length] ? `<img src="${esc(r.crops[r.scores.length])}" alt="">` : "";
      return `<tr><th scope="row">${esc(r.student)}<span class="muted"> ${esc(r.name)}</span></th>${cells}`
        + `<td class="num">${total}</td><td class="${differs ? "flag" : ""}" title="${differs ? esc(S.total_differs) : ""}">${r.total ?? ""}${totalCrop}</td></tr>`;
    }).join("");
    summary.textContent = rows.length ? `${rows.length} ${S.sheets}, ${toCheck} ${S.to_check}` : S.waiting;
  }

  async function poll() {
    if (!editing) {
      try {
        const data = await (await fetch(cfg.rows, { credentials: "same-origin" })).json();
        const next = JSON.stringify(data.rows);
        if (next !== signature) { signature = next; rows = data.rows; render(); }
      } catch (e) { /* next poll */ }
    }
    setTimeout(poll, 2000);
  }

  body.addEventListener("focusin", () => { editing = true; });
  body.addEventListener("focusout", () => { editing = false; });
  body.addEventListener("change", async (event) => {
    const input = event.target.closest("input");
    if (!input) return;
    const value = input.value.trim();
    if (value !== "" && !/^\d{1,2}$/.test(value)) { input.setCustomValidity("0-99"); input.reportValidity(); return; }
    input.setCustomValidity("");
    await fetch(cfg.edit, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
      body: JSON.stringify({ student: input.dataset.student, question: Number(input.dataset.q), value: value === "" ? null : Number(value) }),
    });
    signature = "";
  });

  // The sums as student_number,score, put into the import form's file input.
  document.getElementById("scan-import").addEventListener("submit", (event) => {
    const over = rows.filter((r) => sum(r) > cfg.max_score || r.scores.some((s, i) => s !== null && s > cfg.question_max[i]));
    if (over.length) {
      event.preventDefault();
      summary.textContent = `${S.fix_first} ${over.map((r) => r.student).join(", ")}`;
      summary.dataset.tone = "warn";
      return;
    }
    summary.dataset.tone = "";
    const lines = ["student_number,score", ...rows.map((r) => `${r.student},${sum(r)}`)];
    const file = new File([lines.join("\n") + "\n"], "scanned_sheets.csv", { type: "text/csv" });
    const input = event.target.querySelector("input[type=file]");
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;
    if (!rows.length) event.preventDefault();
  });

  render();
  poll();
}
