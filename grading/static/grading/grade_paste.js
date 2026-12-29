(() => {
  const form = document.getElementById("paste-grades");
  if (!form) return;

  const grid = document.getElementById("grade-grid");
  const status = document.getElementById("paste-grades-status");
  // Same as the server renders "Current": the page language's decimal mark.
  const currentFormat = new Intl.NumberFormat(document.documentElement.lang, { maximumFractionDigits: 2 });
  const button = form.querySelector('button[type="submit"]');
  const csrfToken = form.querySelector('[name="csrfmiddlewaretoken"]').value;
  const roster = JSON.parse(document.getElementById("grade-grid-data").textContent);
  const students = JSON.parse(document.getElementById("grade-grid-students").textContent);
  // Translated per request (#49); "%(n)s" is filled in below, not a Python format.
  const t = JSON.parse(document.getElementById("grade-grid-strings").textContent);

  if (!window.Tabulator) {
    status.textContent = t.could_not_load;
    return;
  }

  const cellErrors = new Map();
  let anchor = null;
  let saving = false;

  const errorKey = (id, field) => `${id}:${field}`;

  const formatCell = (cell) => {
    const content = document.createElement("div");
    content.className = cell.getField() === "score" ? "mark-box" : "";
    const wish = cell.getField() === "score" && cell.getRow().getData().do;
    content.textContent = wish ? t[`will_${wish}`] : cell.getValue() ?? "";
    if (wish) content.classList.add("wish");
    if (cell.getField() === "score" && !content.textContent) content.dataset.empty = t.type_here;

    const message = cellErrors.get(
      errorKey(cell.getRow().getIndex(), cell.getField()),
    );
    if (message) {
      const error = document.createElement("span");
      error.className = "grade-paste-cell-error";
      error.textContent = message;
      content.append(error);
    }
    return content;
  };

  const column = (title, field) => ({
    title,
    field,
    editor: "input",
    editable: () => !saving,
    formatter: formatCell,
    variableHeight: true,
    headerSort: false,
    // Fixed widths so the name takes what is left and wraps between words.
    width: field === "student_number" ? 140 : 112,
    cellClick: (event, cell) => {
      anchor = cell;
      if (event.target instanceof HTMLInputElement) return;
      if (field === "score") cell.edit();
      else grid.focus();
    },
    cellEdited: (cell) => {
      if (field === "score") cell.getRow().getData().do = "";
      cellErrors.delete(errorKey(cell.getRow().getIndex(), cell.getField()));
      cell.getRow().reformat();
      countTyped();
    },
  });

  // Absent, or no mark at all: chosen here, done with Save like the typed ones; a second press takes it back.
  const actions = {
    title: "", field: "_do", headerSort: false, width: 216,
    formatter: (cell) => {
      const row = cell.getRow().getData(), student = students[row.student_number?.trim()], box = document.createElement("div");
      box.className = "row-do";
      for (const wish of ["absent", ...(student?.mark ? ["delete"] : [])]) {
        const key = box.appendChild(document.createElement("button"));
        Object.assign(key, { type: "button", textContent: t[wish] });
        key.setAttribute("aria-label", `${t[wish]}: ${student?.name || row.student_number}`);
        key.setAttribute("aria-pressed", String(row.do === wish));
        key.dataset.do = wish;
      }
      return box;
    },
    cellClick: (event, cell) => {
      const wish = event.target.closest("button")?.dataset.do;
      if (!wish || saving) return;
      const row = cell.getRow(), data = row.getData();
      data.do = data.do === wish ? "" : wish;
      cellErrors.delete(errorKey(row.getIndex(), "score"));
      row.reformat();
      countTyped();
      requestAnimationFrame(() => requestAnimationFrame(() => row.getElement().querySelector(`[data-do="${wish}"]`)?.focus()));
    },
  };

  // Read only, looked up from the student number in the same row.
  const lookup = (key) => ({
    title: key === "name" ? t.name : t.current,
    field: `_${key}`,
    headerSort: false,
    formatter: (cell) => students[cell.getRow().getData().student_number?.trim()]?.[key] || (key === "name" ? cell.getRow().getData().student_number : "") || "",
  });

  const table = new Tabulator(grid, {
    data: roster,
    index: "id",
    layout: "fitColumns",
    editTriggerEvent: "dblclick",
    columns: [
      column(t.student_number, "student_number"),
      lookup("name"),
      lookup("current"),
      column(t.score, "score"),
      actions,
    ],
  });

  table.on("tableBuilt", () => {
    button.disabled = roster.length === 0;
    // Tabulator's scroll wrapper sits between the grid and its rowgroup with
    // no role of its own, which role=grid does not allow (#45). A role of
    // presentation would normally take it out of the a11y tree, but ARIA
    // ignores that on a focusable element, so its tabindex has to go too;
    // every cell already has its own tabindex, so the grid stays keyboard
    // reachable without it.
    const holder = grid.querySelector(".tabulator-tableholder");
    holder?.setAttribute("role", "presentation");
    holder?.removeAttribute("tabindex");
    fitWidth();
    new ResizeObserver(fitWidth).observe(grid);
  });

  // On a narrow screen the current score is left out so the student number,
  // name and score keep room; it is only there to check against.
  // Only on a change: showing or hiding redraws the grid, which would wake
  // the ResizeObserver again and loop.
  let narrow = null;
  const fitWidth = () => {
    const now = grid.clientWidth < 440;
    if (now === narrow) return;
    narrow = now;
    for (const field of ["_current", "student_number"]) table[narrow ? "hideColumn" : "showColumn"](field);
    grid.classList.toggle("narrow", narrow);
    table.getColumn("_do").getDefinition().width = narrow ? 104 : 216;  // what fitColumns reads
    table.getColumn("_do").setWidth(narrow ? 104 : 216);
    table.redraw(true);  // the name takes the room that is left, and rows grow with their words
  };

  // Keyboard: the cell Tab lands on is where a paste starts, like a click,
  // and Enter opens it for editing like a double click (#45).
  grid.addEventListener("focusin", (event) => {
    const cellElement = event.target.closest?.(".tabulator-cell");
    const field = cellElement?.getAttribute("tabulator-field");
    if (field !== "student_number" && field !== "score") return;
    const row = table.getRows().find((r) => r.getElement().contains(cellElement));
    if (row) anchor = row.getCell(field);
  });
  grid.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || saving || !anchor) return;
    if (event.target instanceof HTMLInputElement) return;
    if (!anchor.getElement().contains(document.activeElement)) return;
    event.preventDefault();
    anchor.edit();
  });

  const redrawRows = () => table.getRows().forEach((row) => row.reformat());
  // What is typed stays only on this page until it is saved, so say so and ask before leaving.
  let unsaved = false;
  const countTyped = () => {
    const n = table.getData().filter((row) => row.do || row.score?.trim()).length;
    unsaved = n > 0;
    status.textContent = n ? withN(n === 1 ? t.typed_one : t.typed_other, n) : "";
  };
  addEventListener("beforeunload", (event) => { if (unsaved && !saving) event.preventDefault(); });
  // Enter in a box goes on to the next student, as in a spreadsheet.
  grid.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || !(event.target instanceof HTMLInputElement) || anchor?.getField() !== "score") return;
    const rows = table.getRows(), id = anchor.getRow().getIndex();
    const next = rows[rows.findIndex((row) => row.getIndex() === id) + 1];
    if (next) setTimeout(() => { anchor = next.getCell("score"); anchor.edit(); });
  }, true);
  const withN = (template, n) => template.replace("%(n)s", n);

  grid.addEventListener("paste", async (event) => {
    if (saving) return;
    const inBox = event.target instanceof HTMLInputElement;
    // One value goes into the open box as usual; a column fills the rows below it.
    if (inBox && !/[\t\n\r]./.test(event.clipboardData.getData("text/plain"))) return;

    event.preventDefault();
    if (inBox) anchor?.cancelEdit();
    if (!anchor) {
      status.textContent = t.click_or_tab;
      return;
    }

    const text = event.clipboardData.getData("text/plain")
      .replace(/\r\n?/g, "\n")
      .replace(/\n$/, "");
    if (!text) return;

    const pasted = text.split("\n").map((line) => line.split("\t"));
    const width = anchor.getField() === "score" ? 1 : 2;

    if (pasted.some((cells) => cells.length !== width)) {
      status.textContent = width === 1 ? t.paste_one_column : t.paste_two_columns;
      return;
    }

    const rows = table.getRows();
    const start = rows.findIndex((row) => row.getIndex() === anchor.getRow().getIndex());
    if (start < 0 || start + pasted.length > rows.length) {
      status.textContent = t.does_not_fit;
      return;
    }

    const updates = pasted.map((cells, offset) => ({
      id: rows[start + offset].getIndex(),
      ...(width === 1
        ? {score: cells[0]}
        : {student_number: cells[0], score: cells[1]}),
    }));

    cellErrors.clear();
    await table.updateData(updates);
    redrawRows();
    // The redraw replaces the cells; find the start cell again and keep
    // keyboard focus on it, so Enter and the next paste still work there.
    const [id, field] = [anchor.getRow().getIndex(), anchor.getField()];
    // Two frames: Tabulator redraws the reformatted rows in the next one.
    requestAnimationFrame(() => requestAnimationFrame(() => {
      // Not table.getRow(id): the first row's id is 0, which it treats as "no row".
      anchor = table.getRows().find((row) => row.getIndex() === id).getCell(field);
      const hold = (frames) => {
        // Taller rows are measured and drawn once more, which drops the focus; take it back unless it went elsewhere.
        if (document.activeElement === document.body || frames === 6) anchor.getElement().focus();
        if (frames) requestAnimationFrame(() => hold(frames - 1));
      };
      hold(6);
    }));
    unsaved = true;
    status.textContent = withN(t.rows_pasted, updates.length);
    document.querySelector("canvas.calculator")?.calculator?.act("stack");
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (saving) return;

    saving = true;
    button.disabled = true;
    cellErrors.clear();
    redrawRows();
    status.textContent = t.saving;

    const data = table.getData();

    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({
          rows: data.map(({student_number, score, do: wish}) => ({student_number, score, do: wish || "", seen: students[student_number.trim()]?.mark ?? ""})),
        }),
      });
      const result = await response.json();

      if (response.ok) {
        const wishes = data.some((row) => row.do);
        for (const row of data) {
          const { student_number, score } = row, student = students[student_number.trim()];
          if (student && row.do) {
            Object.assign(student, row.do === "absent" ? { current: t.will_absent, mark: "absent" } : { current: "", mark: "" });
            Object.assign(row, { do: "", score: "" });
            table.getRows().find((r) => r.getIndex() === row.id).update({ score: "" });
            table.getRows().find((r) => r.getIndex() === row.id).getData().do = "";
            continue;
          }
          if (!student || !score.trim()) continue;
          const mark = Number(score.trim().replace(",", "."));
          student.current = currentFormat.format(mark);
          student.mark = String(mark);
        }
        unsaved = false;
        redrawRows();
        const everyone = Object.values(students), graded = everyone.filter((s) => s.current !== "").length;
        const calculator = document.querySelector("canvas.calculator")?.calculator;
        calculator?.type({ text: `${graded}/${everyone.length}`, tone: "good" });
        calculator?.act("five", 2);
        status.textContent = withN(
          wishes ? (result.saved_count === 1 ? t.changed_one : t.changed_other) : result.saved_count === 1 ? t.grade_saved_one : t.grade_saved_other,
          result.saved_count,
        );
        return;
      }

      for (const {row, field, message, current, mark} of result.errors ?? []) {
        // Seen now: pressing Save again replaces it knowingly.
        if (mark !== undefined) Object.assign(students[data[row].student_number.trim()], {current, mark});
        cellErrors.set(errorKey(data[row].id, field), message);
      }
      redrawRows();
      const first = table.getRows().find((row) => row.getIndex() === data[result.errors?.[0]?.row]?.id);
      first?.getElement().scrollIntoView({ block: "center" });
      status.textContent = result.message ?? t.nothing_saved;
    } catch {
      status.textContent = t.save_unconfirmed;
    } finally {
      saving = false;
      button.disabled = false;
    }
  });
})();
