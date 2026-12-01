"""PostgreSQL tables for companies, filings, facts, and ingestion logs."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"

    company_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    cik: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    ticker: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sic: Mapped[str | None] = mapped_column(String(8))
    industry: Mapped[str | None] = mapped_column(String(255))


class MetricDefinition(Base):
    __tablename__ = "metric_definitions"

    metric_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    metric_name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    statement_category: Mapped[str] = mapped_column(String(32), nullable=False)
    period_type: Mapped[str] = mapped_column(String(16), nullable=False)
    canonical_unit: Mapped[str] = mapped_column(String(32), nullable=False)
    formula: Mapped[str | None] = mapped_column(Text)
    derived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mapping_version: Mapped[str] = mapped_column(String(32), nullable=False)


class XbrlMapping(Base):
    __tablename__ = "xbrl_mappings"
    __table_args__ = (
        UniqueConstraint("metric_id", "taxonomy", "xbrl_tag", "mapping_version"),
    )

    mapping_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    metric_id: Mapped[int] = mapped_column(ForeignKey("metric_definitions.metric_id"), nullable=False)
    taxonomy: Mapped[str] = mapped_column(String(32), nullable=False)
    xbrl_tag: Mapped[str] = mapped_column(String(128), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    mapping_version: Mapped[str] = mapped_column(String(32), nullable=False)


class Filing(Base):
    __tablename__ = "filings"

    filing_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.company_id"), nullable=False)
    accession: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    form: Mapped[str] = mapped_column(String(16), nullable=False)
    period_end: Mapped[date | None] = mapped_column(Date)
    filed_at: Mapped[date | None] = mapped_column(Date)
    fiscal_year: Mapped[int | None] = mapped_column(Integer)
    fiscal_period: Mapped[str | None] = mapped_column(String(8))
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    primary_document: Mapped[str | None] = mapped_column(Text)
    raw_path: Mapped[str | None] = mapped_column(Text)
    raw_sha256: Mapped[str | None] = mapped_column(String(64))
    is_amendment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class FinancialFact(Base):
    __tablename__ = "financial_facts"
    __table_args__ = (
        Index("ix_facts_company_metric_period", "company_id", "metric_id", "period_end"),
        Index("ix_facts_accession", "accession"),
    )

    fact_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.company_id"), nullable=False)
    filing_id: Mapped[int | None] = mapped_column(ForeignKey("filings.filing_id"))
    metric_id: Mapped[int] = mapped_column(ForeignKey("metric_definitions.metric_id"), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(28, 6), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    fiscal_period: Mapped[str] = mapped_column(String(8), nullable=False)
    period_basis: Mapped[str] = mapped_column(String(16), nullable=False)
    taxonomy: Mapped[str] = mapped_column(String(32), nullable=False)
    xbrl_tag: Mapped[str] = mapped_column(String(128), nullable=False)
    mapping_priority: Mapped[int] = mapped_column(Integer, nullable=False)
    mapping_version: Mapped[str] = mapped_column(String(32), nullable=False)
    form: Mapped[str] = mapped_column(String(16), nullable=False)
    filed_at: Mapped[date] = mapped_column(Date, nullable=False)
    accession: Mapped[str] = mapped_column(String(32), nullable=False)
    frame: Mapped[str | None] = mapped_column(String(32))
    reported_or_derived: Mapped[str] = mapped_column(String(16), nullable=False, default="reported")
    source_fact_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("filing_id", "section", name="uq_document_chunk_section"),
    )

    chunk_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    filing_id: Mapped[int] = mapped_column(ForeignKey("filings.filing_id"), nullable=False)
    section: Mapped[str] = mapped_column(String(64), nullable=False)
    item: Mapped[str] = mapped_column(String(8), nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    truncated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    chunker_version: Mapped[str] = mapped_column(String(32), nullable=False)


class Passage(Base):
    """Retrieval passage carved from a filing section. Vectors live in FAISS."""

    __tablename__ = "passages"
    __table_args__ = (
        UniqueConstraint("source_anchor", name="uq_passage_source_anchor"),
        Index("ix_passages_filing_section", "filing_id", "section"),
    )

    passage_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    filing_id: Mapped[int] = mapped_column(ForeignKey("filings.filing_id"), nullable=False)
    section: Mapped[str] = mapped_column(String(64), nullable=False)
    item: Mapped[str] = mapped_column(String(8), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    start_offset: Mapped[int] = mapped_column(Integer, nullable=False)
    end_offset: Mapped[int] = mapped_column(Integer, nullable=False)
    source_anchor: Mapped[str] = mapped_column(String(255), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    chunker_version: Mapped[str] = mapped_column(String(32), nullable=False)
    embedding_version: Mapped[str] = mapped_column(String(64), nullable=False)


class IngestionLog(Base):
    __tablename__ = "ingestion_logs"

    log_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    ticker: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    records_written: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detail: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class QualityFlag(Base):
    __tablename__ = "quality_flags"

    flag_id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    ticker: Mapped[str] = mapped_column(String(16), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    fiscal_year: Mapped[int | None] = mapped_column(Integer)
    metric_name: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[str] = mapped_column(Text, nullable=False)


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
