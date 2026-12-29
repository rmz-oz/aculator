// Opens a filled workbook in Google Sheets. With Google connected (GOOGLE_CLIENT_ID) it becomes a sheet in the person's
// own Drive in one step, and aculator may touch only that file. Otherwise the workbook is downloaded and the page says where to drop it.
"use strict";
window.googleSheet = (() => {
  const words = JSON.parse(document.getElementById("google-words").textContent), client = words.client;
  const safe = (text) => String(text ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  if (client) document.head.append(Object.assign(document.createElement("script"), { src: "https://accounts.google.com/gsi/client", async: true }));

  function panel(title, html) {
    document.querySelector("dialog.google-sheet")?.remove();
    const box = document.createElement("dialog");
    box.className = "google-sheet";
    box.setAttribute("aria-labelledby", "google-sheet-title");
    box.innerHTML = `<h2 id="google-sheet-title">${safe(title)}</h2>${html}`;
    box.addEventListener("click", (event) => { if (event.target === box || event.target.closest("[data-close]")) box.close(); });
    box.addEventListener("close", () => box.remove());
    document.body.append(box);
    box.showModal();
    return box;
  }
  const close = `<button type="button" class="action quiet" data-close>${safe(words.close)}</button>`;

  async function workbook(file) {
    const answer = await fetch(file, { credentials: "same-origin" });
    if (!answer.ok) throw new Error(answer.status);
    const said = answer.headers.get("content-disposition") || "", name = /filename\*=utf-8''([^;]+)/i.exec(said)?.[1], plain = /filename="([^"]+)"/.exec(said)?.[1];
    return { blob: await answer.blob(), name: name ? decodeURIComponent(name) : plain || "aculator.xlsx" };
  }
  function byHand({ blob, name }) {
    const url = URL.createObjectURL(blob), link = Object.assign(document.createElement("a"), { href: url, download: name });
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    panel(words.ready, `<ol class="scan-steps"><li>${safe(words.step_file).replace("{name}", `<b>${safe(name)}</b>`)}</li><li>${safe(words.step_drop)}</li><li>${safe(words.step_open)}</li></ol><div class="actions"><a class="action" href="https://drive.google.com/drive/my-drive" target="_blank" rel="noopener">${safe(words.drive)}</a>${close}</div>`);
  }
  const permission = () => new Promise((yes, no) => {
    google.accounts.oauth2.initTokenClient({
      client_id: client, scope: "https://www.googleapis.com/auth/drive.file",
      callback: (answer) => (answer.access_token ? yes(answer.access_token) : no(new Error("refused"))), error_callback: no,
    }).requestAccessToken();
  });
  async function toDrive({ blob, name }, token) {
    const body = new FormData();
    body.append("metadata", new Blob([JSON.stringify({ name: name.replace(/\.xlsx$/, ""), mimeType: "application/vnd.google-apps.spreadsheet" })], { type: "application/json" }));
    body.append("file", blob);
    const answer = await fetch("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=webViewLink", { method: "POST", headers: { Authorization: `Bearer ${token}` }, body });
    if (!answer.ok) throw new Error(answer.status);
    return (await answer.json()).webViewLink;
  }

  // True when the sheet is on its way, false when the workbook could not be made.
  return async (file) => {
    let made;
    try {
      if (client && window.google?.accounts) {
        const asked = permission();  // first, while the click still counts for the pop-up
        asked.catch(() => {});
        made = await workbook(file);
        try {
          const token = await asked;
          panel(words.making, "");
          const link = await toDrive(made, token);
          if (!link?.startsWith("https://docs.google.com/")) throw new Error("no link");
          panel(words.in_drive, `<p>${safe(words.in_drive_line)}</p><div class="actions"><a class="action" href="${safe(link)}" target="_blank" rel="noopener">${safe(words.open)}</a>${close}</div>`);
          return true;
        } catch { /* closed the window or no connection: the file still gets there by hand */ }
      }
      byHand(made || await workbook(file));
      return true;
    } catch {
      panel(words.failed, `<div class="actions">${close}</div>`);
      return false;
    }
  };
})();
