#import "template.typ": report, fig, asks
#import "po_overview.typ": po_overview

#show: report.with(
  course: "CSE 321 Data Systems, final report",
  title: "aculator",
  team: "Django Unchained",
  members: ("Yaren Sargın", "Esin Sarıaltın", "Rana İlgi Yılmaz", "Ramiz Özdemir"),
  repo: "https://github.com/rmz-oz/aculator",
)

= Main features
#asks[What aculator does for a student, an instructor and the head of department.]

= Architecture and classes
#fig("../docs/architecture.png", [What runs: one web app, PostgreSQL 16 on Render, backups and checks in GitHub Actions.], width: 62%)
#fig("../docs/classes.png", [Classes, generated from the models (`manage.py class_diagram`).])
#asks[Database, web app, cache, index, file system, notification and third parties, each as it is or why it is not there.]

= Data model and sizes
#fig("../docs/er.png", [Tables and keys.])
#asks[Rows, columns and raw size of every table (docs/measurements.md); star or snowflake; normalized or not (docs/data-design.md).]

= Indexes, materialized views, partitioning, replication
#asks[Index types and the queries they serve with measured ratios; the score tables and department_po_means; grades partitioned by term; backups and restore test as fault tolerance.]

= Transactions
#asks[Where transactions are and at which isolation level: grade import SERIALIZABLE with retry (decision 0008), refresh after commit, the nightly check on one REPEATABLE READ snapshot (docs/data-design.md, table of every transaction).]

= Who did what
#asks[Each member's part, by name.]

#pagebreak()
#heading(numbering: none)[Appendix: program outcomes and actions]
#po_overview("data/po_overview.json")
