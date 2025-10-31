from __future__ import annotations

from typing import List

from sqlalchemy import select

from backend.db import SessionLocal
from backend.models import Document, DocumentChunk


def fetch_relevant_chunks(query_embedding: list[float], limit: int = 6) -> List[dict]:
    """
    Retrieve the most relevant document chunks for a query embedding using cosine distance.
    """
    stmt = (
        select(
            DocumentChunk.content,
            Document.path.label("source_path"),
            DocumentChunk.chunk_index,
            DocumentChunk.metadata_json,
            Document.candidate_name,
        )
        .join(Document, DocumentChunk.document_id == Document.id)
        .order_by(DocumentChunk.embedding.cosine_distance(query_embedding))
        .limit(limit)
    )

    with SessionLocal() as session:
        result = session.execute(stmt).mappings().all()

    return [dict(row) for row in result]
