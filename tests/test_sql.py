"""Every query in sql/showcase.sql gives the same answer as an independent pandas calculation, and parses as T-SQL.

The queries run on SQLite here; sql/run_on_sqlserver.py runs these same tests against SQL Server 2022.
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sql"))

import build_db  # noqa: E402

T = build_db.tables()
VISITS, LINES, STORES, REPS = T["visits"], T["audit_lines"], T["stores"], T["reps"]
QUERIES = build_db.queries()


@pytest.fixture(scope="module")
def db():
    if os.environ.get("SHOWCASE_SQLSERVER"):        # set by sql/run_on_sqlserver.py
        import sqlserver
        connection = sqlserver.build()
    else:
        connection = build_db.build()
    yield connection
    connection.close()


def run(db, name):
    result = db.execute(QUERIES[name])
    return pd.DataFrame(result.fetchall(), columns=[c[0] for c in result.description])


def same(actual: pd.DataFrame, expected: pd.DataFrame):
    """Equal row by row; rounded figures may differ by the last rounding step only."""
    assert list(actual.columns) == list(expected.columns)
    assert len(actual) == len(expected)
    for column in expected.columns:
        a, e = actual[column].tolist(), expected[column].tolist()
        if expected[column].dtype.kind == "f":
            for x, y in zip(a, e):
                assert (pd.isna(x) and pd.isna(y)) or x == pytest.approx(y, abs=0.051), column
        else:
            assert a == e, column


def audits():
    audited = VISITS[VISITS.visit_id.isin(LINES.visit_id)]
    return audited.sort_values(["store_id", "visit_date", "visit_id"])


DISTRIBUTION = LINES.groupby("visit_id").in_stock.mean() * 100


def latest_distribution():
    latest = audits().groupby("store_id").tail(1)
    return latest.assign(distribution_pct=latest.visit_id.map(DISTRIBUTION))


def test_latest_audit(db):
    latest = latest_distribution()
    expected = pd.DataFrame({"store_id": latest.store_id, "last_audit": latest.visit_date,
                             "distribution_pct": latest.distribution_pct.round(1)}).sort_values("store_id")
    same(run(db, "latest_audit"), expected.reset_index(drop=True))


def test_call_completion(db):
    g = VISITS.groupby("rep_id").agg(completed=("status", lambda s: int((s == "Complete").sum())), planned=("status", "size"))
    g["completion_pct"] = (100 * g.completed / g.planned).round(1)
    g["completion_rank"] = (g.completed / g.planned).rank(ascending=False, method="min").astype(int)
    expected = g.reset_index().sort_values(["completion_rank", "rep_id"]).reset_index(drop=True)
    same(run(db, "call_completion"), expected)


def test_weekly_change(db):
    joined = LINES.merge(VISITS, on="visit_id").merge(STORES[["store_id", "region"]], on="store_id")
    weekly = (joined.groupby(["region", "week_no"]).in_stock.mean() * 100).reset_index(name="distribution_pct")
    weekly["change_on_last_week"] = weekly.groupby("region").distribution_pct.diff().round(1)
    weekly["distribution_pct"] = weekly.distribution_pct.round(1)
    same(run(db, "weekly_change"), weekly)


def test_running_visits(db):
    per_week = VISITS.assign(done=(VISITS.status == "Complete").astype(int)).groupby(["rep_id", "week_no"]).done.sum()
    expected = per_week.reset_index(name="completed")
    expected["completed_to_date"] = expected.groupby("rep_id").completed.cumsum()
    same(run(db, "running_visits"), expected)


def ntile(n: int, buckets: int = 4) -> list[int]:
    sizes = [n // buckets + (1 if i < n % buckets else 0) for i in range(buckets)]
    return [b + 1 for b, size in enumerate(sizes) for _ in range(size)]


def test_store_quartiles(db):
    latest = latest_distribution().merge(STORES[["store_id", "region"]], on="store_id")
    parts = []
    for region, rows in latest.groupby("region"):
        rows = rows.sort_values(["distribution_pct", "store_id"], ascending=[False, True]).copy()
        rows["rank_in_region"] = rows.distribution_pct.rank(ascending=False, method="dense").astype(int)
        rows["quartile"] = ntile(len(rows))
        parts.append(rows)
    expected = pd.concat(parts).sort_values(["region", "quartile", "rank_in_region", "store_id"])
    expected = expected.assign(distribution_pct=expected.distribution_pct.round(1))
    same(run(db, "store_quartiles"), expected[["region", "store_id", "distribution_pct", "rank_in_region", "quartile"]].reset_index(drop=True))


def test_visit_streaks(db):
    rows = []
    for store, weeks in VISITS[VISITS.status == "Complete"].groupby("store_id").week_no:
        best, start, previous, length = None, None, None, 0
        for week in sorted(set(weeks)):
            start, length = (start, length + 1) if previous is not None and week == previous + 1 else (week, 1)
            if best is None or length > best[0]:
                best = (length, start, week)
            previous = week
        rows.append({"store_id": store, "weeks_in_a_row": best[0], "from_week": best[1], "to_week": best[2]})
    expected = pd.DataFrame(rows).sort_values(["weeks_in_a_row", "store_id"], ascending=[False, True]).reset_index(drop=True)
    same(run(db, "visit_streaks"), expected)


def test_gap_closure(db):
    rows = []
    for store, visits in audits().groupby("store_id"):
        if len(visits) < 2:
            continue
        earlier, latest = (LINES[LINES.visit_id == v].set_index("product_id").in_stock for v in visits.visit_id.iloc[-2:])
        gaps = earlier[earlier == 0].index
        closed, still_open = int((latest[gaps] == 1).sum()), int((latest[gaps] == 0).sum())
        pct = round(100 * closed / len(gaps), 1) if len(gaps) else np.nan
        rows.append({"store_id": store, "gaps_closed": closed, "gaps_still_open": still_open, "gap_closure_pct": pct})
    same(run(db, "gap_closure"), pd.DataFrame(rows).astype({"gap_closure_pct": float}))


def test_pilot_lead(db):
    change = {}
    for store, visits in audits().groupby("store_id"):
        if len(visits) >= 2:
            change[store] = DISTRIBUTION[visits.visit_id.iloc[-1]] - DISTRIBUTION[visits.visit_id.iloc[0]]
    frame = pd.Series(change, name="change").rename_axis("store_id").reset_index().merge(STORES, on="store_id").merge(REPS, on="rep_id")
    by_team = frame.groupby("team").change.agg(["mean", "size"])
    expected = pd.DataFrame([{"pilot_lead_points": round(by_team.loc["pilot", "mean"] - by_team.loc["comparison", "mean"], 1),
                              "pilot_stores": int(by_team.loc["pilot", "size"]),
                              "comparison_stores": int(by_team.loc["comparison", "size"])}])
    same(run(db, "pilot_lead"), expected)


def test_every_query_and_the_schema_parse_as_t_sql():
    sqlglot = pytest.importorskip("sqlglot")
    sqlglot.parse((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"), read="tsql")
    for name, sql in QUERIES.items():
        assert sqlglot.parse_one(sql, read="tsql") is not None, name
    assert len(QUERIES) == 8
