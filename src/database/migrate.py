"""CLI helpers for schema setup and Alembic migrations."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

from database.connection import make_engine, prepare_database


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def run_alembic(*args: str) -> int:
    root = project_root()
    load_dotenv(root / ".env")
    cmd = [sys.executable, "-m", "alembic", *args]
    return subprocess.call(cmd, cwd=root)


def bootstrap() -> None:
    """Create tables via SQLAlchemy metadata (dev convenience). Prefer Alembic in deploy."""

    root = project_root()
    load_dotenv(root / ".env")
    engine = make_engine()
    prepare_database(engine)
    engine.dispose()
    print("schema ready via prepare_database()")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="FinSight database setup.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("bootstrap", help="Create schema with SQLAlchemy metadata")
    sub.add_parser("upgrade", help="alembic upgrade head")
    sub.add_parser("current", help="alembic current")
    sub.add_parser("history", help="alembic history")
    args = parser.parse_args(argv)

    if args.command == "bootstrap":
        bootstrap()
        return
    if args.command == "upgrade":
        raise SystemExit(run_alembic("upgrade", "head"))
    if args.command == "current":
        raise SystemExit(run_alembic("current"))
    if args.command == "history":
        raise SystemExit(run_alembic("history"))


if __name__ == "__main__":
    main()
