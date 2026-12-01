"""Pull named sections out of a filing HTML document."""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)


MAX_SECTION_CHARS = 200_000

SECTION_TARGETS = {
    "10-K": {
        "1": "business",
        "1a": "risk_factors",
        "3": "legal_proceedings",
        "7": "mda",
        "8": "financial_statements",
    },
    "10-Q": {
        "1": "financial_statements",
        "1a": "risk_factors",
        "2": "mda",
        "3": "market_risk",
    },
}

_ITEM_RE = re.compile(
    r"(?im)(?:^|\n)\s*item\s+(\d{1,2}[a-z]?)\b\s*[\.\:\-\u2014]?\s*"
)


@dataclass(frozen=True)
class ParsedSection:
    item: str
    section: str
    text: str
    truncated: bool


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style"]):
        tag.decompose()
    for tag in soup.find_all(True):
        name = (tag.name or "").lower()
        if name.endswith("hidden"):
            tag.decompose()
    text = soup.get_text("\n")
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_filing_sections(html: str, form: str) -> list[ParsedSection]:
    base_form = "10-Q" if form.upper().startswith("10-Q") else "10-K"
    targets = SECTION_TARGETS[base_form]
    text = html_to_text(html)
    matches = list(_ITEM_RE.finditer(text))
    spans: dict[str, list[tuple[int, int]]] = {}
    for index, match in enumerate(matches):
        item = match.group(1).lower()
        if item not in targets:
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        spans.setdefault(item, []).append((start, end))

    sections: list[ParsedSection] = []
    for item, label in targets.items():
        choices = spans.get(item) or []
        if not choices:
            continue
        start, end = max(choices, key=lambda pair: pair[1] - pair[0])
        body = text[start:end].strip()
        if len(body) < 40:
            continue
        truncated = len(body) > MAX_SECTION_CHARS
        if truncated:
            body = body[:MAX_SECTION_CHARS]
        sections.append(
            ParsedSection(item=item, section=label, text=body, truncated=truncated)
        )
    return sections
