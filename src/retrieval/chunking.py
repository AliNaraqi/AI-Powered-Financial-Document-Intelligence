"""Split filing sections into overlapping passages with stable anchors."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


_WS = re.compile(r"\s+")


@dataclass(frozen=True)
class PassageDraft:
    section: str
    item: str
    chunk_index: int
    text: str
    start_offset: int
    end_offset: int
    source_anchor: str
    content_hash: str


def normalize_text(text: str) -> str:
    return _WS.sub(" ", text).strip()


def _anchor(filing_id: int, section: str, start: int, end: int, digest: str) -> str:
    return f"filing:{filing_id}|section:{section}|span:{start}-{end}|h:{digest[:12]}"


def chunk_section(
    *,
    filing_id: int,
    section: str,
    item: str,
    text: str,
    target_chars: int = 2800,
    overlap_chars: int = 400,
    min_chars: int = 200,
) -> list[PassageDraft]:
    cleaned = text.replace("\x00", " ")
    if not cleaned.strip():
        return []
    length = len(cleaned)
    if length <= target_chars:
        body = cleaned.strip()
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        return [
            PassageDraft(
                section=section,
                item=item,
                chunk_index=0,
                text=body,
                start_offset=0,
                end_offset=length,
                source_anchor=_anchor(filing_id, section, 0, length, digest),
                content_hash=digest,
            )
        ]

    drafts: list[PassageDraft] = []
    start = 0
    index = 0
    step = max(target_chars - overlap_chars, 1)
    while start < length:
        end = min(start + target_chars, length)
        if end < length:
            # Prefer a break near whitespace so citations stay readable.
            window = cleaned[start:end]
            cut = window.rfind(" ")
            if cut >= int(target_chars * 0.6):
                end = start + cut
        body = cleaned[start:end].strip()
        if len(body) >= min_chars or end >= length:
            digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
            drafts.append(
                PassageDraft(
                    section=section,
                    item=item,
                    chunk_index=index,
                    text=body,
                    start_offset=start,
                    end_offset=end,
                    source_anchor=_anchor(filing_id, section, start, end, digest),
                    content_hash=digest,
                )
            )
            index += 1
        if end >= length:
            break
        start += step
    return drafts
