# Analyst showcase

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
- **The SQL:** every query runs on SQLite against a seeded database and must match an independent pandas calculation.
  The schema and queries use only features SQL Server also has, and a test parses each one as T-SQL with sqlglot. They
  have not been run on a SQL Server instance here.

## Run it

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python test_vs_control/report.py      # rewrite RESULTS.md from the data
python sql/build_db.py showcase.db    # a SQLite database to explore with sql/showcase.sql
```

Open `test_vs_control/test_vs_control.ipynb` in Jupyter to walk through the analysis with charts.

## Licence

MIT.
