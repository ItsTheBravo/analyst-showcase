"""Runs the eight showcase queries on SQL Server 2022 in Docker and checks each one against the same independent pandas
calculation as the SQLite tests.

    python -m pip install --prefer-binary -r sql/requirements-sqlserver.txt     # once
    python sql/run_on_sqlserver.py                                              # with Docker running

It starts a throwaway container from mcr.microsoft.com/mssql/server:2022-latest on port 14333, with a random sa
password that is never shown or saved, loads the seeded synthetic data into a new database, runs tests/test_sql.py
against it, prints the server's version and removes the container. The first run downloads the SQL Server image, which
takes a few minutes.

To use a SQL Server you already have instead of Docker, set SHOWCASE_SQLSERVER ("host,port"), SHOWCASE_SQLSERVER_USER
and SHOWCASE_SQLSERVER_PASSWORD first: the script then skips Docker and works in a new database that it drops at the end.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
IMAGE = "mcr.microsoft.com/mssql/server:2022-latest"
CONTAINER = "analyst-showcase-sqlserver"
sys.path.insert(0, str(HERE))


def docker(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], check=check, capture_output=True, text=True)


def start_container(port: int) -> None:
    if not shutil.which("docker"):
        raise SystemExit("Docker isn't installed or isn't on PATH. Install and start Docker Desktop, then run this again.")
    if docker("info", check=False).returncode != 0:
        raise SystemExit("Docker is installed but not running. Start Docker Desktop, then run this again.")
    if sys.platform == "darwin" and platform.machine() == "arm64":
        print("Apple silicon: the SQL Server image is built for x86-64, so Docker Desktop runs it under Rosetta "
              "(Settings > General > 'Use Rosetta for x86_64/amd64 emulation on Apple Silicon').")
    password = secrets.token_urlsafe(18) + "aA1!"          # meets SQL Server's password rules; used for this run only
    docker("rm", "-f", CONTAINER, check=False)
    print(f"Starting SQL Server 2022 in Docker on port {port} (the first run downloads the image)...", flush=True)
    started = docker("run", "-d", "--name", CONTAINER, "--platform", "linux/amd64", "-e", "ACCEPT_EULA=Y",
                     "-e", f"MSSQL_SA_PASSWORD={password}", "-p", f"{port}:1433", IMAGE, check=False)
    if started.returncode != 0:
        raise SystemExit("docker run failed:\n" + started.stderr.strip())
    os.environ.update({"SHOWCASE_SQLSERVER": f"127.0.0.1,{port}", "SHOWCASE_SQLSERVER_USER": "sa",
                       "SHOWCASE_SQLSERVER_PASSWORD": password})


def wait_until_ready(limit_seconds: int = 240) -> None:
    import sqlserver
    deadline = time.monotonic() + limit_seconds
    while True:
        try:
            sqlserver.connect().close()
            return
        except Exception as error:                          # the server refuses logins until it has finished starting
            if time.monotonic() > deadline:
                raise SystemExit(f"SQL Server didn't accept a login within {limit_seconds} seconds: {error}")
            time.sleep(3)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=14333, help="local port for the container (default 14333)")
    parser.add_argument("--keep", action="store_true", help="leave the container running afterwards")
    args = parser.parse_args()
    if importlib.util.find_spec("pymssql") is None:
        raise SystemExit("pymssql isn't installed: python -m pip install --prefer-binary -r sql/requirements-sqlserver.txt")
    own_server = bool(os.environ.get("SHOWCASE_SQLSERVER"))
    if not own_server:
        start_container(args.port)
    try:
        wait_until_ready()
        import pytest
        import sqlserver
        server = sqlserver.version()
        print("Server:", server, flush=True)
        result = pytest.main(["-q", "-p", "no:cacheprovider", str(ROOT / "tests" / "test_sql.py")])
        if result == 0:
            print(f"All eight queries matched their pandas answers on {server}.")
        return int(result)
    finally:
        if not own_server and not args.keep:
            docker("rm", "-f", CONTAINER, check=False)


if __name__ == "__main__":
    raise SystemExit(main())
