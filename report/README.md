# Final reports

Both reports share `template.typ`: no cover page, team, members and repository at the top of page one, figures and code at 125%. The headings follow the report formats on ALMS; the limit is eight pages.

```sh
python manage.py report_data          # numbers for po_overview.typ, from the database
cd report
typst compile --root .. --font-path fonts cse311.typ ../docs/slides/aculator_CSE311_Final_Report.pdf
typst compile --root .. --font-path fonts cse321.typ ../docs/slides/aculator_CSE321_Final_Report.pdf
```

The printed versions are kept in `docs/slides/` as `aculator_CSE311_Final_Report.pdf` and `aculator_CSE321_Final_Report.pdf`.

| File | Holds |
|---|---|
| `charts.typ`, `use_cases.typ` | figures of the CSE 311 report |
| `diagrams.typ`, `sizes.typ` | figures and table sizes of the CSE 321 report |
| `data/github_stats.json`, `data/table_sizes.json` | GitHub activity and table sizes, 29 December 2026 |
| `po_overview.typ` | PO results of the demo data; not in the printed reports |

CI builds both on every pull request and push to `main`, after the tests, so the CSE 311 report shows that run's coverage (`data/coverage.json`, from `scripts/coverage_summary.py`); the PDFs are under the run's artifacts. Fonts: Schibsted Grotesk, SIL Open Font License (fonts/OFL.txt).
