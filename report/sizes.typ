#import "template.typ": *
// Every table of the public schema (data/table_sizes.json): demo data, after VACUUM FULL,
// pg_table_size and pg_total_relation_size, partitions added up.
#let sizes() = {
  let rows = json("data/table_sizes.json")
  let size(b) = if b >= 1048576 { str(calc.round(b / 1048576, digits: 1)) + " MB" } else { str(calc.round(b / 1024)) + " kB" }
  let num(n) = { let s = str(n); if s.len() > 3 { s.slice(0, s.len() - 3) + "," + s.slice(s.len() - 3) } else { s } }
  let name(r) = if r.kind == "p" { r.name + " (11 partitions)" } else if r.kind == "m" { r.name + "" } else { r.name }
  let rows = rows.sorted(key: r => -r.data)
  let half = calc.ceil(rows.len() / 2)
  let side(list) = tbl(
    columns: (1fr, auto, auto, auto), align: (left, right, right, right), size: 9pt, inset: (x: 3pt, y: 2.9pt),
    header: ([Table], [Rows], [Cols], [Raw size]),
    ..list.map(r => (name(r), num(r.rows), str(r.cols), size(r.data))).flatten(),
  )
  grid(columns: (1.07fr, 1fr), column-gutter: 10pt, side(rows.slice(0, half)), side(rows.slice(half)))
}
