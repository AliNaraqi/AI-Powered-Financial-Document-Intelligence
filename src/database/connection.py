"""Create the local ingestion schema."""

from __future__ import annotations

import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from database.models import LATEST_FACT_VIEW, Base


def ingest_database_url() -> str:
    url = os.environ.get("INGEST_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("INGEST_DATABASE_URL is not set. Copy .env.example to .env.")
    return url


def make_engine(url: str | None = None) -> Engine:
    return create_engine(url or ingest_database_url(), future=True)


PASSAGE_FTS_SQL = """
ALTER TABLE passages
    ADD COLUMN IF NOT EXISTS search_vector tsvector;

UPDATE passages
SET search_vector = to_tsvector('english', coalesce(chunk_text, ''))
WHERE search_vector IS NULL;

CREATE INDEX IF NOT EXISTS ix_passages_search_vector
    ON passages
    USING GIN (search_vector);
"""


def prepare_database(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text(LATEST_FACT_VIEW))
        connection.execute(text(PASSAGE_FTS_SQL))
