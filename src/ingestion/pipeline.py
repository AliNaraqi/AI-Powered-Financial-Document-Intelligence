"""Load the two-company pilot from SEC EDGAR into local PostgreSQL."""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import yaml
from dotenv import load_dotenv
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from database.connection import make_engine, prepare_database
from database.models import (
    Company,
    DocumentChunk,
    Filing,
    FinancialFact,
    IngestionLog,
    MetricDefinition,
    QualityFlag,
    XbrlMapping,
)
from ingestion.filing_parser import parse_filing_sections
from ingestion.quality import record_flags
from ingestion.sec_client import SecClient
from ingestion.xbrl_extractor import FactCandidate, MetricSpec, extract_facts

CHUNKER_VERSION = "sections-v1"
LOG = logging.getLogger("ingestion")


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def load_metrics(path: Path) -> tuple[str, str, list[MetricSpec]]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    metrics = [
        MetricSpec(
            name=item["name"],
            statement=item["statement"],
            period_type=item["period_type"],
            unit=item["unit"],
            tags=tuple(item.get("tags") or ()),
            derived=bool(item.get("derived", False)),
            formula=item.get("formula"),
        )
        for item in raw["metrics"]
    ]
    return raw["mapping_version"], raw["taxonomy"], metrics


def load_companies(path: Path) -> tuple[dict, list[dict]]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    pilot = [company for company in raw["companies"] if company.get("pilot")]
    return raw["coverage"], pilot


def column_block(payload: dict) -> dict | None:
    if "accessionNumber" in payload:
        return payload
    recent = (payload.get("filings") or {}).get("recent")
    if isinstance(recent, dict) and "accessionNumber" in recent:
        return recent
    return None


def filing_rows(block: dict, forms: set[str], fiscal_years: set[int]) -> list[dict]:
    rows: list[dict] = []
    count = len(block.get("accessionNumber") or [])
    for index in range(count):
        form = block["form"][index]
        if form not in forms:
            continue
        report_date = block["reportDate"][index] or ""
        window_start = f"{min(fiscal_years) - 1}-07-01"
        window_end = f"{max(fiscal_years)}-12-31"
        if report_date < window_start or report_date > window_end:
            continue
        rows.append(
            {
                "accession": block["accessionNumber"][index],
                "form": form,
                "filed_at": block["filingDate"][index],
                "period_end": report_date,
                "primary_document": block["primaryDocument"][index],
            }
        )
    return rows


def archive_url(cik: str, accession: str, document: str | None = None) -> str:
    cik_int = str(int(cik))
    folder = accession.replace("-", "")
    name = document or f"{accession}-index.html"
    return f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{folder}/{name}"


def upsert_reference_data(
    session: Session,
    metrics: list[MetricSpec],
    taxonomy: str,
    mapping_version: str,
) -> dict[str, int]:
    ids: dict[str, int] = {}
    for metric in metrics:
        existing = session.scalar(
            select(MetricDefinition).where(MetricDefinition.metric_name == metric.name)
        )
        if existing is None:
            existing = MetricDefinition(
                metric_name=metric.name,
                statement_category=metric.statement,
                period_type=metric.period_type,
                canonical_unit=metric.unit,
                formula=metric.formula,
                derived=metric.derived,
                mapping_version=mapping_version,
            )
            session.add(existing)
            session.flush()
        else:
            existing.formula = metric.formula
            existing.derived = metric.derived
            existing.mapping_version = mapping_version
        ids[metric.name] = existing.metric_id
        for priority, tag in enumerate(metric.tags):
            session.execute(
                pg_insert(XbrlMapping)
                .values(
                    metric_id=existing.metric_id,
                    taxonomy=taxonomy,
                    xbrl_tag=tag,
                    priority=priority,
                    mapping_version=mapping_version,
                )
                .on_conflict_do_nothing(
                    index_elements=["metric_id", "taxonomy", "xbrl_tag", "mapping_version"]
                )
            )
    return ids


def upsert_company(session: Session, company: dict, submissions: dict) -> Company:
    row = session.scalar(select(Company).where(Company.cik == company["cik"]))
    if row is None:
        row = Company(
            cik=company["cik"],
            ticker=company["ticker"],
            company_name=submissions.get("name") or company["name"],
            sic=submissions.get("sic"),
            industry=submissions.get("sicDescription"),
        )
        session.add(row)
        session.flush()
    else:
        row.company_name = submissions.get("name") or row.company_name
        row.sic = submissions.get("sic")
        row.industry = submissions.get("sicDescription")
    return row


def upsert_filings(session: Session, company_id: int, cik: str, rows: list[dict]) -> dict[str, Filing]:
    stored: dict[str, Filing] = {}
    for row in rows:
        filing = session.scalar(select(Filing).where(Filing.accession == row["accession"]))
        if filing is None:
            filing = Filing(
                company_id=company_id,
                accession=row["accession"],
                form=row["form"],
                source_url=archive_url(cik, row["accession"]),
                is_amendment=row["form"].endswith("/A"),
            )
            session.add(filing)
        filing.period_end = _date(row["period_end"])
        filing.filed_at = _date(row["filed_at"])
        filing.fiscal_year = filing.period_end.year if filing.period_end else None
        filing.fiscal_period = "FY" if row["form"].startswith("10-K") else None
        filing.primary_document = row["primary_document"]
        filing.source_url = archive_url(cik, row["accession"])
        session.flush()
        stored[row["accession"]] = filing
    return stored


def ensure_filing_stub(session: Session, company_id: int, cik: str, fact: FactCandidate) -> Filing:
    filing = session.scalar(select(Filing).where(Filing.accession == fact.accession))
    if filing is not None:
        return filing
    filing = Filing(
        company_id=company_id,
        accession=fact.accession,
        form=fact.form,
        period_end=fact.period_end,
        filed_at=fact.filed_at,
        fiscal_year=fact.fiscal_year,
        fiscal_period=fact.fiscal_period,
        source_url=archive_url(cik, fact.accession),
        is_amendment=fact.form.endswith("/A"),
    )
    session.add(filing)
    session.flush()
    return filing


def upsert_facts(
    session: Session,
    *,
    company_id: int,
    cik: str,
    metric_ids: dict[str, int],
    facts: list[FactCandidate],
) -> int:
    if not facts:
        return 0
    filings: dict[str, int] = {}
    payload = []
    for fact in facts:
        if fact.accession not in filings:
            filings[fact.accession] = ensure_filing_stub(session, company_id, cik, fact).filing_id
        payload.append(
            {
                "company_id": company_id,
                "filing_id": filings[fact.accession],
                "metric_id": metric_ids[fact.metric_name],
                "value": fact.value,
                "unit": fact.unit,
                "period_start": fact.period_start,
                "period_end": fact.period_end,
                "fiscal_year": fact.fiscal_year,
                "fiscal_period": fact.fiscal_period,
                "period_basis": fact.period_basis,
                "taxonomy": fact.taxonomy,
                "xbrl_tag": fact.xbrl_tag,
                "mapping_priority": fact.mapping_priority,
                "mapping_version": fact.mapping_version,
                "form": fact.form,
                "filed_at": fact.filed_at,
                "accession": fact.accession,
                "frame": fact.frame,
                "reported_or_derived": "reported",
                "source_fact_key": fact.source_fact_key,
            }
        )
    inserted = 0
    for start in range(0, len(payload), 500):
        batch = payload[start : start + 500]
        result = session.scalars(
            pg_insert(FinancialFact)
            .values(batch)
            .on_conflict_do_nothing(index_elements=["source_fact_key"])
            .returning(FinancialFact.fact_id)
        )
        inserted += len(result.all())
    return inserted


def store_sections(
    session: Session,
    filing: Filing,
    html: str,
) -> int:
    sections = parse_filing_sections(html, filing.form)
    if not sections:
        return 0
    for section in sections:
        digest = hashlib.sha256(section.text.encode("utf-8")).hexdigest()
        session.execute(
            pg_insert(DocumentChunk)
            .values(
                filing_id=filing.filing_id,
                section=section.section,
                item=section.item,
                chunk_text=section.text,
                content_hash=digest,
                truncated=section.truncated,
                chunker_version=CHUNKER_VERSION,
            )
            .on_conflict_do_update(
                constraint="uq_document_chunk_section",
                set_={
                    "chunk_text": section.text,
                    "item": section.item,
                    "content_hash": digest,
                    "truncated": section.truncated,
                    "chunker_version": CHUNKER_VERSION,
                },
            )
        )
    return len(sections)


def write_quality_report(session: Session, run_id: str, path: Path) -> None:
    fact_count = session.scalar(select(func.count()).select_from(FinancialFact)) or 0
    filing_count = session.scalar(select(func.count()).select_from(Filing)) or 0
    chunk_count = session.scalar(select(func.count()).select_from(DocumentChunk)) or 0
    companies = session.scalars(select(Company).order_by(Company.ticker)).all()
    flags = session.scalars(select(QualityFlag).where(QualityFlag.run_id == run_id)).all()
    lines = [
        "# Week 1 data quality report",
        "",
        f"Run `{run_id}` stored {fact_count} reported facts, {filing_count} filings, and {chunk_count} filing sections.",
        "",
        "Values are the dollars or per-share amounts reported to the SEC. Nothing in this report was scaled or estimated.",
        "",
        "## Annual figures used for the pilot check",
        "",
    ]
    for company in companies:
        lines.append(f"### {company.ticker} — {company.company_name}")
        lines.append("")
        lines.append("| Fiscal year | Metric | Value | Tag | Period end | Accession |")
        lines.append("|---:|---|---:|---|---|---|")
        rows = session.execute(
            select(
                FinancialFact.fiscal_year,
                MetricDefinition.metric_name,
                FinancialFact.value,
                FinancialFact.xbrl_tag,
                FinancialFact.period_end,
                FinancialFact.accession,
                FinancialFact.mapping_priority,
                FinancialFact.filed_at,
            )
            .join(MetricDefinition, MetricDefinition.metric_id == FinancialFact.metric_id)
            .where(
                FinancialFact.company_id == company.company_id,
                FinancialFact.fiscal_period == "FY",
                FinancialFact.period_basis.in_(("annual", "instant")),
                MetricDefinition.metric_name.in_(
                    ("revenue", "net_income", "assets", "liabilities", "equity", "operating_cash_flow")
                ),
            )
            .order_by(
                FinancialFact.fiscal_year,
                MetricDefinition.metric_name,
                FinancialFact.mapping_priority,
                FinancialFact.filed_at.desc(),
            )
        ).all()
        seen: set[tuple] = set()
        for row in rows:
            key = (row.fiscal_year, row.metric_name)
            if key in seen:
                continue
            seen.add(key)
            lines.append(
                f"| {row.fiscal_year} | {row.metric_name} | {row.value} | {row.xbrl_tag} | {row.period_end} | {row.accession} |"
            )
        lines.append("")
    lines.append("## Flags")
    lines.append("")
    if not flags:
        lines.append("No flags.")
    else:
        lines.append("| Company | Code | Year | Metric | Detail |")
        lines.append("|---|---|---:|---|---|")
        for flag in flags:
            year = "" if flag.fiscal_year is None else str(flag.fiscal_year)
            metric = flag.metric_name or ""
            detail = flag.detail.replace("|", "/")
            lines.append(f"| {flag.ticker} | {flag.code} | {year} | {metric} | {detail} |")
    lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ingest(refresh: bool = False) -> str:
    root = project_root()
    load_dotenv(root / ".env")
    coverage, companies = load_companies(root / "configs" / "companies.yaml")
    mapping_version, taxonomy, metrics = load_metrics(root / "configs" / "metrics.yaml")
    fiscal_years = set(coverage["fiscal_years"])
    forms = set(coverage["forms"])
    user_agent = os.environ.get("SEC_USER_AGENT", "").strip()
    interval = float(os.environ.get("SEC_MIN_INTERVAL_SECONDS", "0.15"))
    engine = make_engine()
    prepare_database(engine)
    run_id = str(uuid.uuid4())
    client = SecClient(
        user_agent=user_agent,
        cache_dir=root / "data" / "raw" / "sec",
        min_interval_seconds=interval,
    )
    try:
        with Session(engine) as session:
            metric_ids = upsert_reference_data(session, metrics, taxonomy, mapping_version)
            session.commit()
        for company in companies:
            started = datetime.now(timezone.utc)
            ticker = company["ticker"]
            cik = company["cik"]
            LOG.info("ingest %s", ticker)
            submissions = client.get_json(
                f"https://data.sec.gov/submissions/CIK{cik}.json",
                f"submissions/CIK{cik}",
                refresh=refresh,
            )
            rows = filing_rows(column_block(submissions) or {}, forms, fiscal_years)
            covered_10k = {
                int(row["period_end"][:4])
                for row in rows
                if row["form"].startswith("10-K") and row["period_end"]
            }
            for extra in (submissions.get("filings") or {}).get("files") or []:
                if fiscal_years.issubset(covered_10k):
                    break
                name = extra["name"]
                extra_payload = client.get_json(
                    f"https://data.sec.gov/submissions/{name}",
                    f"submissions/{name}",
                    refresh=refresh,
                )
                extra_rows = filing_rows(column_block(extra_payload) or {}, forms, fiscal_years)
                rows.extend(extra_rows)
                covered_10k.update(
                    int(row["period_end"][:4])
                    for row in extra_rows
                    if row["form"].startswith("10-K") and row["period_end"]
                )
            facts_json = client.get_json(
                f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
                f"companyfacts/CIK{cik}",
                refresh=refresh,
            )
            facts, warnings = extract_facts(
                facts_json,
                metrics,
                taxonomy=taxonomy,
                mapping_version=mapping_version,
                fiscal_years=fiscal_years,
                forms=forms,
            )
            with Session(engine) as session:
                stored_company = upsert_company(session, company, submissions)
                upsert_filings(session, stored_company.company_id, cik, rows)
                inserted = upsert_facts(
                    session,
                    company_id=stored_company.company_id,
                    cik=cik,
                    metric_ids=metric_ids,
                    facts=facts,
                )
                section_count, empty_docs = _download_sections(
                    session,
                    client,
                    cik,
                    refresh,
                )
                for accession in empty_docs:
                    session.add(
                        QualityFlag(
                            run_id=run_id,
                            ticker=ticker,
                            code="parser_empty",
                            detail=f"No named sections were found in {accession}.",
                        )
                    )
                record_flags(
                    session,
                    run_id=run_id,
                    ticker=ticker,
                    company_id=stored_company.company_id,
                    metrics=metrics,
                    fiscal_years=sorted(fiscal_years),
                    extractor_warnings=warnings,
                )
                session.add(
                    IngestionLog(
                        run_id=run_id,
                        ticker=ticker,
                        source="sec_companyfacts",
                        status="ok",
                        records_written=inserted,
                        warning_count=len(set(warnings)),
                        detail=f"sections={section_count}; extracted={len(facts)}",
                        started_at=started,
                        finished_at=datetime.now(timezone.utc),
                    )
                )
                session.commit()
                LOG.info("%s inserted %s new facts", ticker, inserted)
        with Session(engine) as session:
            report = root / "reports" / "data_quality_week1.md"
            write_quality_report(session, run_id, report)
            LOG.info("wrote %s", report)
    finally:
        client.close()
        engine.dispose()
    return run_id


def _download_sections(
    session: Session, client: SecClient, cik: str, refresh: bool
) -> tuple[int, list[str]]:
    company = session.scalar(select(Company).where(Company.cik == cik))
    if company is None:
        return 0, []
    filings = session.scalars(
        select(Filing).where(
            Filing.company_id == company.company_id,
            Filing.primary_document.is_not(None),
        )
    ).all()
    written = 0
    empty: list[str] = []
    for filing in filings:
        document = filing.primary_document or ""
        if not document.lower().endswith((".htm", ".html")):
            continue
        free = shutil.disk_usage(project_root()).free
        if free < 3 * 1024**3:
            LOG.warning("stopping HTML downloads; free disk is below 3 GB")
            empty.append("disk-space")
            break
        safe_name = Path(document).name
        path, digest = client.get_file(
            archive_url(cik, filing.accession, document),
            f"filings/{filing.accession}/{safe_name}",
            refresh=refresh,
        )
        existing_chunks = session.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.filing_id == filing.filing_id)
        )
        previous_hash = filing.raw_sha256
        filing.raw_path = str(path)
        filing.raw_sha256 = digest
        if previous_hash == digest and existing_chunks and not refresh:
            continue
        html = path.read_text(encoding="utf-8", errors="replace")
        parsed = store_sections(session, filing, html)
        if parsed == 0:
            empty.append(filing.accession)
        written += parsed
    return written, empty


def _date(value: str):
    from datetime import date

    return date.fromisoformat(value[:10]) if value else None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ingest the SEC pilot companies.")
    parser.add_argument("--refresh", action="store_true", help="Ignore the local SEC cache.")
    args = parser.parse_args(argv)
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(levelname)s %(message)s")
    ingest(refresh=args.refresh)


if __name__ == "__main__":
    main()
