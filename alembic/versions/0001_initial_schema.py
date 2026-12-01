"""Initial FinSight schema, latest-fact view, and passage FTS.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-01
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


LATEST_FACT_VIEW = """
CREATE OR REPLACE VIEW v_financial_facts_latest AS
SELECT DISTINCT ON (
    company_id,
    metric_id,
    period_basis,
    COALESCE(period_start, DATE '0001-01-01'),
    period_end,
    unit
)
    fact_id,
    company_id,
    filing_id,
    metric_id,
    value,
    unit,
    period_start,
    period_end,
    fiscal_year,
    fiscal_period,
    period_basis,
    taxonomy,
    xbrl_tag,
    mapping_priority,
    form,
    filed_at,
    accession,
    reported_or_derived,
    source_fact_key
FROM financial_facts
WHERE reported_or_derived = 'reported'
ORDER BY
    company_id,
    metric_id,
    period_basis,
    COALESCE(period_start, DATE '0001-01-01'),
    period_end,
    unit,
    mapping_priority ASC,
    filed_at DESC,
    fact_id DESC
"""


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("company_id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("cik", sa.String(10), nullable=False, unique=True),
        sa.Column("ticker", sa.String(16), nullable=False, unique=True),
        sa.Column("company_name", sa.String(255), nullable=False),
        sa.Column("sic", sa.String(8)),
        sa.Column("industry", sa.String(255)),
    )
    op.create_table(
        "metric_definitions",
        sa.Column("metric_id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("metric_name", sa.String(64), nullable=False, unique=True),
        sa.Column("statement_category", sa.String(32), nullable=False),
        sa.Column("period_type", sa.String(16), nullable=False),
        sa.Column("canonical_unit", sa.String(32), nullable=False),
        sa.Column("formula", sa.Text()),
        sa.Column("derived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("mapping_version", sa.String(32), nullable=False),
    )
    op.create_table(
        "xbrl_mappings",
        sa.Column("mapping_id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("metric_id", sa.BigInteger(), sa.ForeignKey("metric_definitions.metric_id"), nullable=False),
        sa.Column("taxonomy", sa.String(32), nullable=False),
        sa.Column("xbrl_tag", sa.String(128), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("mapping_version", sa.String(32), nullable=False),
        sa.UniqueConstraint("metric_id", "taxonomy", "xbrl_tag", "mapping_version"),
    )
    op.create_table(
        "filings",
        sa.Column("filing_id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("company_id", sa.BigInteger(), sa.ForeignKey("companies.company_id"), nullable=False),
        sa.Column("accession", sa.String(32), nullable=False, unique=True),
        sa.Column("form", sa.String(16), nullable=False),
        sa.Column("period_end", sa.Date()),
        sa.Column("filed_at", sa.Date()),
        sa.Column("fiscal_year", sa.Integer()),
        sa.Column("fiscal_period", sa.String(8)),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("primary_document", sa.Text()),
        sa.Column("raw_path", sa.Text()),
        sa.Column("raw_sha256", sa.String(64)),
        sa.Column("is_amendment", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "financial_facts",
        sa.Column("fact_id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("company_id", sa.BigInteger(), sa.ForeignKey("companies.company_id"), nullable=False),
        sa.Column("filing_id", sa.BigInteger(), sa.ForeignKey("filings.filing_id")),
        sa.Column("metric_id", sa.BigInteger(), sa.ForeignKey("metric_definitions.metric_id"), nullable=False),
        sa.Column("value", sa.Numeric(28, 6), nullable=False),
        sa.Column("unit", sa.String(32), nullable=False),
        sa.Column("period_start", sa.Date()),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("fiscal_period", sa.String(8), nullable=False),
        sa.Column("period_basis", sa.String(16), nullable=False),
        sa.Column("taxonomy", sa.String(32), nullable=False),
        sa.Column("xbrl_tag", sa.String(128), nullable=False),
        sa.Column("mapping_priority", sa.Integer(), nullable=False),
        sa.Column("mapping_version", sa.String(32), nullable=False),
        sa.Column("form", sa.String(16), nullable=False),
        sa.Column("filed_at", sa.Date(), nullable=False),
        sa.Column("accession", sa.String(32), nullable=False),
        sa.Column("frame", sa.String(32)),
        sa.Column("reported_or_derived", sa.String(16), nullable=False, server_default="reported"),
        sa.Column("source_fact_key", sa.String(64), nullable=False, unique=True),
    )
    op.create_index(
        "ix_facts_company_metric_period",
        "financial_facts",
        ["company_id", "metric_id", "period_end"],
    )
    op.create_index("ix_facts_accession", "financial_facts", ["accession"])
    op.create_table(
        "document_chunks",
        sa.Column("chunk_id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("filing_id", sa.BigInteger(), sa.ForeignKey("filings.filing_id"), nullable=False),
        sa.Column("section", sa.String(64), nullable=False),
        sa.Column("item", sa.String(8), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("truncated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("chunker_version", sa.String(32), nullable=False),
        sa.UniqueConstraint("filing_id", "section", name="uq_document_chunk_section"),
    )
    op.create_table(
        "passages",
        sa.Column("passage_id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("filing_id", sa.BigInteger(), sa.ForeignKey("filings.filing_id"), nullable=False),
        sa.Column("section", sa.String(64), nullable=False),
        sa.Column("item", sa.String(8), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column("source_anchor", sa.String(255), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("chunker_version", sa.String(32), nullable=False),
        sa.Column("embedding_version", sa.String(64), nullable=False),
        sa.UniqueConstraint("source_anchor", name="uq_passage_source_anchor"),
    )
    op.create_index("ix_passages_filing_section", "passages", ["filing_id", "section"])
    op.create_table(
        "ingestion_logs",
        sa.Column("log_id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("ticker", sa.String(16), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("records_written", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warning_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("detail", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "quality_flags",
        sa.Column("flag_id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("ticker", sa.String(16), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("fiscal_year", sa.Integer()),
        sa.Column("metric_name", sa.String(64)),
        sa.Column("detail", sa.Text(), nullable=False),
    )
    op.execute(sa.text(LATEST_FACT_VIEW))
    op.execute(sa.text("ALTER TABLE passages ADD COLUMN IF NOT EXISTS search_vector tsvector"))
    op.execute(
        sa.text(
            "UPDATE passages SET search_vector = to_tsvector('english', coalesce(chunk_text, '')) "
            "WHERE search_vector IS NULL"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX IF NOT EXISTS ix_passages_search_vector "
            "ON passages USING GIN (search_vector)"
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP INDEX IF EXISTS ix_passages_search_vector"))
    op.execute(sa.text("DROP VIEW IF EXISTS v_financial_facts_latest"))
    op.drop_table("quality_flags")
    op.drop_table("ingestion_logs")
    op.drop_index("ix_passages_filing_section", table_name="passages")
    op.drop_table("passages")
    op.drop_table("document_chunks")
    op.drop_index("ix_facts_accession", table_name="financial_facts")
    op.drop_index("ix_facts_company_metric_period", table_name="financial_facts")
    op.drop_table("financial_facts")
    op.drop_table("filings")
    op.drop_table("xbrl_mappings")
    op.drop_table("metric_definitions")
    op.drop_table("companies")
