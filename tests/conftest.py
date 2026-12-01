"""Shared pytest helpers."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session


@pytest.fixture
def seeded_session():
    """Yield a DB session only when AAPL/MSFT pilot data is present."""

    if not os.environ.get("INGEST_DATABASE_URL"):
        pytest.skip("INGEST_DATABASE_URL is not set")
    from database.connection import make_engine
    from database.models import Company

    engine = make_engine()
    with Session(engine) as session:
        tickers = set(session.scalars(select(Company.ticker)).all())
        if not {"AAPL", "MSFT"}.issubset(tickers):
            pytest.skip("Pilot companies are not ingested in this database")
        yield session
    engine.dispose()
