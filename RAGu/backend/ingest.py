from __future__ import annotations

import argparse
import asyncio
import hashlib
import logging
import os
import sys
from pathlib import Path
from typing import Iterable

from langchain_community.document_loaders import PyPDFLoader
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import delete, select

from backend.db import get_session, init_db
from backend.models import Document, DocumentChunk
from backend.settings import settings

LOGGER = logging.getLogger(__name__)


async def ensure_ingestion_on_startup() -> None:
    """Kick off ingestion when the FastAPI app boots."""
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, run_ingestion_if_needed, False)


def run_ingestion_if_needed(force: bool = False) -> None:
    """Ingest CV PDFs if they are new or updated."""
    configure_logging()
    if not ensure_google_api_key():
        LOGGER.error("Missing GEMINI_API_KEY; skipping ingestion.")
        return

    init_db()
    pdf_dir = Path(settings.cv_directory)
    if not pdf_dir.exists():
        LOGGER.warning("CV directory %s does not exist; skipping ingestion.", pdf_dir)
        return

    pdf_paths = sorted(pdf_dir.glob("**/*.pdf"))
    if not pdf_paths:
        LOGGER.warning("No PDF files found under %s; ingestion skipped.", pdf_dir)
        return

    splitter = RecursiveCharacterTextSplitter(chunk_size=1200, chunk_overlap=150)
    embeddings = GoogleGenerativeAIEmbeddings(model=settings.embedding_model)

    with get_session() as session:
        for pdf_path in pdf_paths:
            checksum = compute_checksum(pdf_path)

            document: Document | None = session.execute(
                select(Document).where(Document.path == str(pdf_path))
            ).scalar_one_or_none()

            needs_reingest = force or document is None or document.checksum != checksum
            if not needs_reingest:
                LOGGER.info("Skipping %s (no changes detected).", pdf_path.name)
                continue

            if document:
                LOGGER.info("Reingesting %s (checksum updated).", pdf_path.name)
                session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
                session.delete(document)
                session.flush()

            document = Document(path=str(pdf_path), checksum=checksum)
            session.add(document)
            session.flush()  # populate document.id for relation

            chunks = load_and_split_pdf(pdf_path, splitter)
            if not chunks:
                LOGGER.warning("No text extracted from %s; skipping.", pdf_path.name)
                continue

            document.candidate_name = extract_candidate_name(chunks)

            embeddings_list = embeddings.embed_documents([chunk.page_content for chunk in chunks], output_dimensionality=768)
            for index, (chunk, vector) in enumerate(zip(chunks, embeddings_list)):
                chunk_metadata = dict(chunk.metadata or {})
                session.add(
                    DocumentChunk(
                        document_id=document.id,
                        chunk_index=index,
                        content=chunk.page_content,
                        embedding=vector,
                        metadata_json=chunk_metadata,
                    )
                )

            LOGGER.info("Ingested %s with %d chunks.", pdf_path.name, len(chunks))


def load_and_split_pdf(pdf_path: Path, splitter: RecursiveCharacterTextSplitter):
    loader = PyPDFLoader(str(pdf_path))
    documents = loader.load()
    if not documents:
        return []

    return splitter.split_documents(documents)

_BANNED_TOKENS = {
    "profile",
    "summary",
    "experience",
    "skills",
    "skill",
    "languages",
    "community",
    "education",
    "projects",
    "technologies",
    "toolkit",
    "road",
    "ecosystem",
    "connected",
    "python",
    "terraform",
    "bigquery",
    "mysql",
    "apache",
    "beam",
    "palette",
    "strategic",
    "planning",
    "slotting",
    "optimization",
    "inclusive",
    "onboarding",
    "refugee",
    "talent",
    "hub",
    "english",
    "spanish",
    "articulate",
    "figma",
    "brand",
    "transformation",
}


def extract_candidate_name(chunks) -> str | None:
    text = "\n".join(chunk.page_content for chunk in chunks)

    name = _derive_name_from_email(text)
    if name:
        return name

    name = _find_title_case_name(text)
    if name:
        return name

    name = _find_uppercase_name(text)
    if name:
        return name

    return None


def _find_title_case_name(text: str) -> str | None:
    for line in text.splitlines():
        candidate = " ".join(part.strip() for part in line.split())
        if not candidate:
            continue
        parts = candidate.split()
        if not (2 <= len(parts) <= 4):
            continue
        if any(token.lower() in _BANNED_TOKENS for token in parts):
            continue
        if any(char.isdigit() for char in candidate):
            continue
        if ":" in candidate or "@" in candidate:
            continue
        if all(_is_title_case_word(part) for part in parts):
            return " ".join(part.capitalize() for part in parts)
    return None


def _find_uppercase_name(text: str) -> str | None:
    for line in text.splitlines():
        candidate = " ".join(part.strip() for part in line.split())
        if not candidate or len(candidate) > 40:
            continue
        parts = candidate.split()
        if not (2 <= len(parts) <= 3):
            continue
        if any(token.lower() in _BANNED_TOKENS for token in parts):
            continue
        if any(len(part) <= 1 for part in parts):
            continue
        if all(part.isupper() for part in parts):
            return " ".join(part.capitalize() for part in parts)
    return None


def _derive_name_from_email(text: str) -> str | None:
    import re

    match = re.search(r"([a-zA-Z]+(?:[._-][a-zA-Z]+)+)@", text)
    if not match:
        return None

    local = match.group(1)
    parts = [part for part in re.split(r"[._-]+", local) if part]
    if len(parts) < 2:
        return None
    formatted = [part.capitalize() for part in parts[:3]]
    return " ".join(formatted)


def _is_title_case_word(word: str) -> bool:
    cleaned = word.replace("-", "").replace("'", "")
    if not cleaned.isalpha():
        return False
    return word[0].isupper() and any(char.islower() for char in word[1:])


def compute_checksum(path: Path) -> str:
    sha256 = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def configure_logging() -> None:
    if logging.getLogger().handlers:
        return
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )


def ensure_google_api_key() -> bool:
    if not settings.gemini_api_key:
        LOGGER.warning("GEMINI_API_KEY not configured.")
        return False
    os.environ.setdefault("GOOGLE_API_KEY", settings.gemini_api_key)
    return True


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest CV PDFs into the vector store.")
    parser.add_argument("--force", action="store_true", help="Reingest all PDFs regardless of checksum.")
    args = parser.parse_args(list(argv) if argv is not None else None)
    run_ingestion_if_needed(force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
