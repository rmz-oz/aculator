<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screens/logo-dark.svg">
  <img src="report/logo.svg" alt="aculator" width="260">
</picture>

[![CI](https://github.com/rmz-oz/aculator/actions/workflows/ci.yml/badge.svg)](https://github.com/rmz-oz/aculator/actions/workflows/ci.yml)

Universities have to show that their graduates reach the program outcomes (PO), such as problem solving or teamwork.
Course grades already hold that information. aculator does the calculation: which question measures which learning
outcome (LO), which learning outcome serves which PO, and what that means for each student.

We built it for CSE 311 Software Engineering and CSE 321 Data Systems at Acıbadem University in Fall 2026.

![An instructor's calendar](docs/screens/calendar.png)

## Try it

https://aculator.onrender.com runs with made-up students and grades. The first page can take a minute, because the free
server sleeps when nobody uses it. Sign in with one of these names; the password is the same name.

| Name | Sees |
|---|---|
| `esin` | a student's own scores and the grades behind them |
| `doruk` | an instructor's courses: marks, exam papers read with a phone, class results |
| `ahmet` | the head's view of the department, and the MÜDEK accreditation page |

The calculator on the pages is Ada. She answers questions about what is on the screen.
The full calculation is on the page [How aculator works](https://aculator.onrender.com/how/).

## Run it on your computer

With Docker:

```
docker compose up
```

Then open http://localhost:8000 and use the same three names. If port 5432 is taken, start it with
`DB_PORT=5433 docker compose up`. `docker compose down -v` deletes the data.

To change the code you need Python 3.12 and gettext, and only the database runs in Docker:

```
docker compose up -d db
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py compilemessages -i .venv
python manage.py demo_data
DEMO=1 python manage.py runserver
```

`DEMO=1` opens the three accounts to everybody, so never set it where real students are. The other settings are in
`.env.example`. Reading photos of papers and free questions to Ada need `ANTHROPIC_API_KEY`.

## Tests

```
python manage.py test
```

The browser tests need Playwright:

```
pip install -r requirements-e2e.txt && playwright install chromium
python manage.py test e2e
```

Both run on every pull request. When they pass on `main`, the new version goes live by itself.

## Reports

- [CSE 311 final report](docs/slides/aculator_CSE311_Final_Report.pdf), how we worked
- [CSE 321 final report](docs/slides/aculator_CSE321_Final_Report.pdf), what we built
- [Mid semester report](docs/slides/aculator_Midsemester_Report.pdf) and [slides](https://rmz-oz.github.io/aculator/slides/mid_semester.html)

## Where things are

| | |
|---|---|
| [docs/decisions](docs/decisions) | why we chose what we chose, one page each |
| [Architecture](docs/architecture.png), [classes](docs/classes.png), [tables](docs/er.png) | diagrams |
| [docs/failures.md](docs/failures.md) | backups, and what to do when something breaks |
| [docs/demo_scenarios.md](docs/demo_scenarios.md) | the mistakes we put into the made-up data on purpose |
| `/api/docs/` on the site | the read-only API |
| [CONTRIBUTING.md](CONTRIBUTING.md), [project board](https://github.com/users/rmz-oz/projects/1) | how we work |

## Team

We are Django Unchained: Ramiz Özdemir (lead, architecture), Esin Sarıaltın (backend, calculation),
Yaren Sargın (database) and Rana İlgi Yılmaz (product owner, frontend).
