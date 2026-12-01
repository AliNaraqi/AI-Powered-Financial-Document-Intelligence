"""Map Company Facts JSON onto canonical metrics without filling gaps."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal


ALLOWED_FORMS = {"10-K", "10-Q", "10-K/A", "10-Q/A"}


@dataclass(frozen=True)
class MetricSpec:
    name: str
    statement: str
    period_type: str
    unit: str
    tags: tuple[str, ...]
    derived: bool = False
    formula: str | None = None


@dataclass(frozen=True)
class FactCandidate:
    metric_name: str
    taxonomy: str
    xbrl_tag: str
    mapping_priority: int
    mapping_version: str
    value: Decimal
    unit: str
    period_start: date | None
    period_end: date
    fiscal_year: int
    fiscal_period: str
    form: str
    filed_at: date
    accession: str
    period_basis: str
    frame: str | None
    source_fact_key: str


def classify_period(
    period_start: date | None,
    period_end: date | None,
    fiscal_period: str | None,
) -> str:
    """Separate a reported quarter from a year-to-date total and from a snapshot.

    Balance-sheet facts have no start date. A 10-Q often carries both a
    single-quarter duration and a cumulative year-to-date duration under the
    same fiscal period label, so the length of the interval decides.
    """

    if period_start is None:
        return "instant"
    if period_end is None:
        return "other"
    days = (period_end - period_start).days
    label = (fiscal_period or "").upper()
    if label == "FY" or days >= 300:
        return "annual"
    if days <= 140:
        return "quarter"
    if label in {"Q2", "Q3", "Q4"} or days < 300:
        return "ytd"
    return "other"


def source_fact_key(
    *,
    taxonomy: str,
    xbrl_tag: str,
    unit: str,
    period_start: date | None,
    period_end: date,
    accession: str,
    form: str,
    filed_at: date,
    value: Decimal,
) -> str:
    raw = "|".join(
        [
            taxonomy,
            xbrl_tag,
            unit,
            period_start.isoformat() if period_start else "",
            period_end.isoformat(),
            accession,
            form,
            filed_at.isoformat(),
            format(value, "f"),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return datetime.strptime(value[:10], "%Y-%m-%d").date()


def to_decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, str):
        try:
            return Decimal(value)
        except Exception:
            return None
    return None


def tag_priority(metrics: list[MetricSpec]) -> dict[str, tuple[MetricSpec, int]]:
    found: dict[str, tuple[MetricSpec, int]] = {}
    for metric in metrics:
        if metric.derived:
            continue
        for index, tag in enumerate(metric.tags):
            found.setdefault(tag, (metric, index))
    return found


def assign_fiscal_years(facts: list[FactCandidate]) -> list[FactCandidate]:
    """Give each column its own fiscal year.

    Company Facts stamps every column in a filing with that filing's fiscal
    year, including prior-year comparisons. The newest period end in the
    filing keeps the stamped year. Each earlier column moves back by the
    number of years between the two period ends.
    """

    groups: dict[tuple, list[FactCandidate]] = defaultdict(list)
    for fact in facts:
        groups[(fact.accession, fact.metric_name, fact.period_basis, fact.fiscal_period)].append(
            fact
        )
    adjusted: list[FactCandidate] = []
    for group in groups.values():
        anchor = max(group, key=lambda fact: fact.period_end)
        for fact in group:
            shift = round((anchor.period_end - fact.period_end).days / 365)
            adjusted.append(replace(fact, fiscal_year=anchor.fiscal_year - shift))
    return adjusted


def extract_facts(
    companyfacts: dict,
    metrics: list[MetricSpec],
    *,
    taxonomy: str,
    mapping_version: str,
    fiscal_years: set[int],
    forms: set[str],
) -> tuple[list[FactCandidate], list[str]]:
    """Return reported facts and warning codes. Missing metrics are not invented."""

    priorities = tag_priority(metrics)
    facts_root = (companyfacts.get("facts") or {}).get(taxonomy) or {}
    seen: set[str] = set()
    extracted: list[FactCandidate] = []
    warnings: list[str] = []

    for tag, payload in facts_root.items():
        match = priorities.get(tag)
        if match is None:
            continue
        metric, priority = match
        units = payload.get("units") or {}
        rows = units.get(metric.unit) or []
        if metric.unit not in units and units:
            warnings.append(f"unit_mismatch:{metric.name}:{','.join(sorted(units))}")
        for row in rows:
            form = str(row.get("form") or "")
            if form not in forms:
                continue
            fiscal_year = row.get("fy")
            if isinstance(fiscal_year, float) and fiscal_year.is_integer():
                fiscal_year = int(fiscal_year)
            if not isinstance(fiscal_year, int):
                continue
            value = to_decimal(row.get("val"))
            period_end = parse_date(row.get("end"))
            filed_at = parse_date(row.get("filed"))
            accession = str(row.get("accn") or "")
            if value is None or period_end is None or filed_at is None or not accession:
                warnings.append(f"incomplete_fact:{metric.name}:{tag}")
                continue
            period_start = parse_date(row.get("start"))
            if metric.period_type == "instant":
                period_start = None
            elif period_start is None:
                warnings.append(f"missing_duration_start:{metric.name}:{tag}")
                continue
            basis = classify_period(period_start, period_end, row.get("fp"))
            if metric.period_type == "instant" and basis != "instant":
                continue
            if metric.period_type == "duration" and basis == "instant":
                continue
            key = source_fact_key(
                taxonomy=taxonomy,
                xbrl_tag=tag,
                unit=metric.unit,
                period_start=period_start,
                period_end=period_end,
                accession=accession,
                form=form,
                filed_at=filed_at,
                value=value,
            )
            if key in seen:
                continue
            seen.add(key)
            extracted.append(
                FactCandidate(
                    metric_name=metric.name,
                    taxonomy=taxonomy,
                    xbrl_tag=tag,
                    mapping_priority=priority,
                    mapping_version=mapping_version,
                    value=value,
                    unit=metric.unit,
                    period_start=period_start,
                    period_end=period_end,
                    fiscal_year=fiscal_year,
                    fiscal_period=str(row.get("fp") or ""),
                    form=form,
                    filed_at=filed_at,
                    accession=accession,
                    period_basis=basis,
                    frame=row.get("frame"),
                    source_fact_key=key,
                )
            )
    corrected = [
        fact for fact in assign_fiscal_years(extracted) if fact.fiscal_year in fiscal_years
    ]
    return corrected, warnings


def latest_vintage(facts: list[FactCandidate]) -> list[FactCandidate]:
    """One reported fact per metric and exact date interval.

    A later filing wins. Equal filing dates keep the higher-priority tag,
    which is the earlier entry in the mapping registry.
    """

    chosen: dict[tuple, FactCandidate] = {}
    for fact in facts:
        key = (
            fact.metric_name,
            fact.period_basis,
            fact.period_start,
            fact.period_end,
            fact.unit,
        )
        current = chosen.get(key)
        if current is None or _outranks(fact, current):
            chosen[key] = fact
    return list(chosen.values())


def _outranks(candidate: FactCandidate, current: FactCandidate) -> bool:
    if candidate.filed_at != current.filed_at:
        return candidate.filed_at > current.filed_at
    if candidate.mapping_priority != current.mapping_priority:
        return candidate.mapping_priority < current.mapping_priority
    return candidate.source_fact_key > current.source_fact_key
