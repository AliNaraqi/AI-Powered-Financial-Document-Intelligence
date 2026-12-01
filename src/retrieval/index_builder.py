"""Build passage rows, fit the local embedder, and write the FAISS-style index."""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from database.connection import make_engine, prepare_database
from database.models import DocumentChunk, Filing, Passage
from retrieval.chunking import chunk_section
from retrieval.embeddings import LocalEmbedder
from retrieval.vector_search import FaissPassageIndex

LOG = logging.getLogger("retrieval.index")


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def load_retrieval_config(path: Path | None = None) -> dict:
    root = project_root()
    config_path = path or (root / "configs" / "retrieval.yaml")
    return yaml.safe_load(config_path.read_text(encoding="utf-8"))


def build_passages(session: Session, config: dict) -> int:
    chunking = config["chunking"]
    chunker_version = config["chunker_version"]
    embedding_version = config["embedding_version"]
    session.execute(delete(Passage))
    sections = session.scalars(select(DocumentChunk)).all()
    count = 0
    for section in sections:
        drafts = chunk_section(
            filing_id=section.filing_id,
            section=section.section,
            item=section.item,
            text=section.chunk_text,
            target_chars=chunking["target_chars"],
            overlap_chars=chunking["overlap_chars"],
            min_chars=chunking["min_chars"],
        )
        for draft in drafts:
            session.add(
                Passage(
                    filing_id=section.filing_id,
                    section=draft.section,
                    item=draft.item,
                    chunk_index=draft.chunk_index,
                    chunk_text=draft.text,
                    start_offset=draft.start_offset,
                    end_offset=draft.end_offset,
                    source_anchor=draft.source_anchor,
                    content_hash=draft.content_hash,
                    chunker_version=chunker_version,
                    embedding_version=embedding_version,
                )
            )
            count += 1
    session.flush()
    session.execute(
        text(
            """
            UPDATE passages
            SET search_vector = to_tsvector('english', coalesce(chunk_text, ''))
            """
        )
    )
    return count


def build_faiss_index(session: Session, config: dict, root: Path) -> dict:
    passages = session.execute(
        select(
            Passage.passage_id,
            Passage.chunk_text,
            Passage.source_anchor,
            Filing.accession,
            Filing.form,
            Filing.fiscal_year,
            Filing.filed_at,
        )
        .join(Filing, Filing.filing_id == Passage.filing_id)
        .order_by(Passage.passage_id)
    ).all()
    if not passages:
        raise RuntimeError("No passages to index. Run ingestion first.")

    texts = [row.chunk_text for row in passages]
    ids = [row.passage_id for row in passages]
    embedder = LocalEmbedder(dim=384)
    embedder.fit(texts)
    vectors = embedder.encode(texts)
    index = FaissPassageIndex.build(vectors, ids)

    directory = root / config["index"]["directory"]
    embedder.save(directory)
    index.save(directory, config["index"]["index_name"], config["index"]["meta_name"])
    return {
        "passages": len(ids),
        "dim": len(vectors[0]) if vectors else 0,
        "directory": str(directory),
        "embedding_version": embedder.version,
        "backend": "indexflatip-local",
    }


def build_index() -> dict:
    root = project_root()
    load_dotenv(root / ".env")
    config = load_retrieval_config()
    engine = make_engine()
    prepare_database(engine)
    with Session(engine) as session:
        passage_count = build_passages(session, config)
        session.commit()
        LOG.info("wrote %s passages", passage_count)
        summary = build_faiss_index(session, config, root)
        session.commit()
    engine.dispose()
    return summary


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Build FAISS-style retrieval index.")
    parser.parse_args(argv)
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(levelname)s %(message)s")
    summary = build_index()
    print(summary)


if __name__ == "__main__":
    main()
