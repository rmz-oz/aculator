// Click a column heading to sort the class report by it.
// A score column sorts lowest first, so the students who need help come up;
// a second click turns it round. The name column keeps the server's order,
// which puts Student2 before Student10. Cells without a score go last.
(() => {
  for (const table of document.querySelectorAll("table.sortable")) {
    const body = table.tBodies[0];
    const headings = [...table.tHead.rows[0].cells];
    headings.forEach((heading, column) => {
      const button = heading.querySelector("button.sort");
      if (!button) return;
      button.addEventListener("click", () => {
        const up = heading.getAttribute("aria-sort") !== "ascending";
        for (const other of headings) other.removeAttribute("aria-sort");
        heading.setAttribute("aria-sort", up ? "ascending" : "descending");
        const key = (row) => {
          const value = row.cells[column].dataset.sort;
          return value === undefined ? null : Number(value);
        };
        const rows = [...body.rows].sort((a, b) => {
          const x = key(a), y = key(b);
          if (x === null || y === null) return (x === null) - (y === null);
          return up ? x - y : y - x;
        });
        body.append(...rows);
      });
    });
  }
})();
