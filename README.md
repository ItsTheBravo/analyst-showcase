# Analyst showcase

[![ci](https://github.com/ItsTheBravo/analyst-showcase/actions/workflows/ci.yml/badge.svg)](https://github.com/ItsTheBravo/analyst-showcase/actions/workflows/ci.yml) [![Runs from a clean clone](https://github.com/ItsTheBravo/analyst-showcase/actions/workflows/run-from-clone.yml/badge.svg)](https://github.com/ItsTheBravo/analyst-showcase/actions/workflows/run-from-clone.yml)

Two small pieces of analyst work. Everything runs on synthetic data: every store, rep, product and figure is invented,
and no client data is used.

| Folder | What it shows |
|---|---|
| [test_vs_control/](test_vs_control/) | A pilot read the way a manager should hear it. The pilot lead is the pilot group's change minus the comparison group's. The intervals resample reps, because reps (not stores) were put in the pilot, and there is a permutation test. A "what went mixed" section covers store format, individual reps, unequal starting points and stores that changed hands mid-pilot. The findings are written by code from the numbers ([RESULTS.md](test_vs_control/RESULTS.md)), and because the data carry a planted effect, an answer key shows whether the method found it. |
| [sql/](sql/) | Eight annotated queries using CTEs and window functions: latest row per group, conditional aggregation with `RANK`, `LAG`, running totals, `DENSE_RANK` and `NTILE`, gaps and islands, a pivot with conditional `MAX`, and the pilot lead in SQL. |

## How each piece is checked

- **The analysis:** unit tests on hand-sized tables (the lead formula; a baseline adjustment that removes a pure
  regression towards the mean); the planted effect must fall inside the intervals; `RESULTS.md` must be exactly what the
  data give.
- **The notebook:** committed without outputs, and a test runs every cell from top to bottom.
- **The SQL:** every query runs on SQLite against a seeded database and must match an independent pandas calculation,
  and a test parses each one as T-SQL with sqlglot. CI also runs the same tests on SQL Server 2022 in Docker
  ([sql/run_on_sqlserver.py](sql/run_on_sqlserver.py)): on 4 Dec 2026 all eight matched on Microsoft SQL Server 2022
  (RTM-CU28) 16.0.4325.4.

## How to run it

You need Git and Python 3.12.

**Windows (PowerShell)**
```powershell
git clone https://github.com/ItsTheBravo/analyst-showcase.git
cd analyst-showcase
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
python test_vs_control/report.py      # rewrite RESULTS.md from the data
python sql/build_db.py showcase.db    # a SQLite database to explore with sql/showcase.sql
```
If PowerShell blocks `Activate.ps1`, skip it and type `.venv\Scripts\python` in place of `python`.

**macOS**
```bash
git clone https://github.com/ItsTheBravo/analyst-showcase.git
cd analyst-showcase
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python test_vs_control/report.py
python sql/build_db.py showcase.db
```

Open `test_vs_control/test_vs_control.ipynb` in Jupyter to walk through the analysis with charts. The `run-from-clone`
workflow runs these steps on Windows and macOS whenever this section or the requirements change.

### The SQL on SQL Server, in one command

With Docker Desktop running:

```bash
python -m pip install --prefer-binary -r sql/requirements-sqlserver.txt
python sql/run_on_sqlserver.py
```

It starts a throwaway SQL Server 2022 container on port 14333, with a random password that is never shown. It loads the
seeded data, runs the eight queries against the same pandas answers, prints the server's version and removes the
container. The first run downloads the image. The image is built for x86-64, so on an Apple-silicon Mac, first turn on
"Use Rosetta for x86_64/amd64 emulation on Apple Silicon" in Docker Desktop's settings. To use a SQL Server you already
have, see the script's header.

## What this proves

- Reading a pilot honestly: a test-versus-control lead with intervals that resample reps (the unit that was put in the
  pilot), a permutation test, and a "what went mixed" section, all checked against a planted effect.
- SQL that holds up on two engines: eight annotated queries (CTEs, window functions, gaps and islands, a conditional
  pivot), each checked against an independent pandas calculation on SQLite and on SQL Server 2022.
- Reproducible analysis: seeded synthetic data, findings written by code from the numbers, and a notebook that the
  tests run from top to bottom.

## Licence

MIT.

Built with GitHub Copilot.
