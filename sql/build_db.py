"""Builds the synthetic field-sales database for the SQL showcase. Seeded, so every build is identical.

    python sql/build_db.py showcase.db      # a SQLite file to explore; queries are in showcase.sql
"""
from __future__ import annotations

import datetime as dt
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
WEEKS = range(36, 48)
PRODUCTS = [f"PR{i:02d}" for i in range(1, 15)]


def tables(seed: int = 11) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    reps = pd.DataFrame({"rep_id": [f"R{i:02d}" for i in range(1, 13)], "team": ["pilot"] * 4 + ["comparison"] * 8})
    team = dict(zip(reps.rep_id, reps.team))
    stores = pd.DataFrame([{"store_id": f"S{n:03d}", "store_format": "small" if rng.random() < 0.6 else "large",
                            "region": str(rng.choice(["North", "South", "West"])), "rep_id": rep}
                           for n, rep in enumerate((r for r in reps.rep_id for _ in range(10)), start=1)])
    stocked = {store: float(rng.uniform(0.55, 0.90)) for store in stores.store_id}
    visits, lines = [], []
    for week in WEEKS:
        for store in stores.itertuples():
            if rng.random() > 0.8:                     # not on this week's plan
                continue
            status = str(rng.choice(["Complete", "Incomplete", "Not Made"], p=[0.85, 0.08, 0.07]))
            visit_id = len(visits) + 1
            visits.append({"visit_id": visit_id, "store_id": store.store_id, "rep_id": store.rep_id, "week_no": week,
                           "visit_date": dt.date.fromisocalendar(2026, week, int(rng.integers(1, 6))).isoformat(),
                           "status": status})
            if status == "Complete" and rng.random() < 0.5:     # about half of completed calls include an audit
                lift = 0.012 if team[store.rep_id] == "pilot" else 0.004
                stocked[store.store_id] = min(0.98, stocked[store.store_id] + lift)
                lines += [{"visit_id": visit_id, "product_id": product, "in_stock": int(rng.random() < stocked[store.store_id])}
                          for product in PRODUCTS]
    return {"reps": reps, "stores": stores, "visits": pd.DataFrame(visits), "audit_lines": pd.DataFrame(lines)}


def build(path: str = ":memory:", seed: int = 11) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.executescript((HERE / "schema.sql").read_text(encoding="utf-8"))
    for name, frame in tables(seed).items():
        rows = [tuple(v.item() if hasattr(v, "item") else v for v in row) for row in frame.itertuples(index=False, name=None)]
        marks = ", ".join("?" * len(frame.columns))
        connection.executemany(f"INSERT INTO {name} ({', '.join(frame.columns)}) VALUES ({marks})", rows)
    connection.commit()
    return connection


def queries() -> dict[str, str]:
    """The named queries in showcase.sql, in file order."""
    found = {}
    for part in (HERE / "showcase.sql").read_text(encoding="utf-8").split("-- name: ")[1:]:
        name, body = part.split("\n", 1)
        found[name.strip()] = body.strip()
    return found


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "showcase.db"
    if Path(target).exists():
        raise SystemExit(f"{target} exists; delete it first")
    build(target).close()
    print("built", target)
