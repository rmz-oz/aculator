# Final reports

Both reports share `template.typ`: no cover page, team, members and repository at the top of page one, figures and code at 125%. Each section starts with what the report format asks of it, in a grey bar; delete the bar once the section answers it.

```sh
python manage.py report_data          # numbers for the appendix, from the database
cd report
typst compile --root .. --font-path fonts cse311.typ
typst compile --root .. --font-path fonts cse321.typ
```

CI builds both on every push, after the tests, so the CSE 311 report shows that run's coverage (`data/coverage.json`, from `scripts/coverage_summary.py`); the PDFs are under the run's artifacts. Fonts: Schibsted Grotesk, SIL Open Font License (fonts/OFL.txt).
