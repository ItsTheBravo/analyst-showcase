"""Loads the showcase schema and seeded data into SQL Server, so tests/test_sql.py can run the same eight queries there.

Used by run_on_sqlserver.py through two environment variables: SHOWCASE_SQLSERVER ("host,port") and
SHOWCASE_SQLSERVER_PASSWORD (with SHOWCASE_SQLSERVER_USER, default "sa"). Each run works in a new database with a
random name and drops it at the end, so it never touches an existing one.
"""
from __future__ import annotations

import datetime as dt
import decimal
import os
import secrets

import build_db

BATCH = 500        # rows per INSERT; SQL Server allows up to 1,000 rows in one VALUES list


def _settings() -> dict:
    host, _, port = os.environ["SHOWCASE_SQLSERVER"].partition(",")
    return {"server": host, "port": int(port or 1433), "user": os.environ.get("SHOWCASE_SQLSERVER_USER", "sa"),
            "password": os.environ["SHOWCASE_SQLSERVER_PASSWORD"], "login_timeout": 10}


def connect(database: str = "master"):
    import pymssql
    return pymssql.connect(database=database, autocommit=True, **_settings())


def version() -> str:
    with connect() as connection:
        cursor = connection.cursor()
        cursor.execute("SELECT @@VERSION")
        return cursor.fetchone()[0].splitlines()[0].strip()


def _plain(value):
    """SQL Server returns DECIMAL and DATE values; the tests compare floats and ISO date strings, as SQLite gives."""
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return value


class _Result:
    def __init__(self, cursor):
        self.description = cursor.description
        self._rows = [tuple(_plain(v) for v in row) for row in cursor.fetchall()]

    def fetchall(self):
        return self._rows


class Database:
    """The two calls the SQL tests make on a SQLite connection (execute, close), on SQL Server."""

    def __init__(self, name: str):
        self.name = name
        self.connection = connect(name)

    def execute(self, sql: str) -> _Result:
        cursor = self.connection.cursor()
        cursor.execute(sql)
        return _Result(cursor)

    def close(self) -> None:
        self.connection.close()
        with connect() as master:
            master.cursor().execute(f"ALTER DATABASE [{self.name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
                                    f"DROP DATABASE [{self.name}]")


def build(seed: int = 11) -> Database:
    name = "analyst_showcase_" + secrets.token_hex(4)
    with connect() as master:
        master.cursor().execute(f"CREATE DATABASE [{name}]")
    db = Database(name)
    cursor = db.connection.cursor()
    cursor.execute((build_db.HERE / "schema.sql").read_text(encoding="utf-8"))
    for table, frame in build_db.tables(seed).items():
        rows = [tuple(v.item() if hasattr(v, "item") else v for v in row) for row in frame.itertuples(index=False, name=None)]
        marks = "(" + ", ".join(["%s"] * len(frame.columns)) + ")"
        for start in range(0, len(rows), BATCH):
            chunk = rows[start:start + BATCH]
            cursor.execute(f"INSERT INTO {table} ({', '.join(frame.columns)}) VALUES " + ", ".join([marks] * len(chunk)),
                           tuple(v for row in chunk for v in row))
    return db
