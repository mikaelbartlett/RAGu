from __future__ import annotations

import argparse
import os
from typing import Iterable, Any
import re

from markdown import Markdown

from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

from backend.db import init_db
from backend.retriever import fetch_relevant_chunks
from backend.settings import settings

SYSTEM_PROMPT = (
    "You are an assistant that answers questions about candidate CVs using only the provided excerpts. "
    "If the answer cannot be determined from the context, say you do not know."
)


def ensure_google_api_key() -> bool:
    if not settings.gemini_api_key:
        return False
    os.environ.setdefault("GOOGLE_API_KEY", settings.gemini_api_key)
    return True


def _extract_answer_text(response: Any) -> str:
    content = getattr(response, "content", None)
    if isinstance(content, str):
        return content
    collected: list[str] = []
    if isinstance(content, list):
        for part in content:
            if isinstance(part, dict):
                text = part.get("text")
            else:
                text = getattr(part, "text", None)
            if text:
                collected.append(text)
    if collected:
        return "\n".join(collected)
    return str(response)


def _choose_display_name(chunk: dict, fallback: str) -> str:
    candidate = chunk.get("candidate_name")
    if candidate and _looks_like_display_name(candidate):
        return candidate

    inferred = _find_title_case_in_text(chunk.get("content", ""))
    if inferred and _looks_like_display_name(inferred):
        return inferred

    return fallback


def _looks_like_display_name(candidate: str) -> bool:
    parts = candidate.split()
    if not (2 <= len(parts) <= 4):
        return False
    if any(len(part) <= 1 for part in parts):
        return False
    return all(part[0].isupper() and part[1:].islower() for part in parts if len(part) > 1)


def _find_title_case_in_text(text: str) -> str | None:
    for line in text.splitlines():
        candidate = " ".join(part.strip() for part in line.split())
        if not candidate:
            continue
        parts = candidate.split()
        if not (2 <= len(parts) <= 3):
            continue
        if all(part[0].isupper() and part[1:].islower() for part in parts if len(part) > 1):
            return " ".join(part.capitalize() for part in parts)
    return None


def _format_history_for_prompt(history: list[dict[str, str]]) -> str:
    lines: list[str] = []
    for message in history:
        role = message.get("role", "user")
        content = message.get("content", "").strip()
        if not content:
            continue
        role_label = "User" if role == "user" else "Assistant"
        lines.append(f"{role_label}: {content}")
    return "\n".join(lines)


def _compose_query_text(question: str, history: list[dict[str, str]]) -> str:
    user_turns = [msg.get("content", "") for msg in history if msg.get("role") == "user"]
    user_turns.append(question)
    combined = "\n".join(filter(None, user_turns))
    return combined if combined else question


def answer_question(
    question: str, top_k: int = 6, history: list[dict[str, str]] | None = None
) -> dict[str, object]:
    if not ensure_google_api_key():
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    init_db()

    history = history or []

    embeddings = GoogleGenerativeAIEmbeddings(model=settings.embedding_model)
    query_text = _compose_query_text(question, history)
    query_vector = embeddings.embed_query(query_text, output_dimensionality=768)

    chunks = fetch_relevant_chunks(query_vector, limit=top_k)
    if not chunks:
        return {
            "answer": "I could not find any relevant information in the indexed CVs.",
            "sources": [],
            "context": [],
        }

    context_snippets = []
    for idx, chunk in enumerate(chunks):
        filename = os.path.basename(chunk["source_path"])
        candidate = _choose_display_name(chunk, filename)
        snippet = (
            f"[{idx + 1}] ({candidate} | {filename} #chunk{chunk['chunk_index']}) "
            f"{chunk['content']}"
        )
        context_snippets.append(snippet)

    history_block = ""
    if history:
        history_block = "Conversation so far:\n" + _format_history_for_prompt(history) + "\n\n"
    context_block = "\n".join(context_snippets)

    prompt = (
        f"{SYSTEM_PROMPT}\n\n"
        f"{history_block}"
        f"Context:\n{context_block}\n\n"
        f"Question: {question}\n"
        "Answer:"
    )

    chat = ChatGoogleGenerativeAI(
        model=settings.generative_model,
        temperature=0.2,
    )

    response = chat.invoke(prompt)
    answer_text = _extract_answer_text(response)

    unique_sources = sorted({
        (
            _choose_display_name(chunk, os.path.basename(chunk["source_path"])),
            os.path.basename(chunk["source_path"]),
        )
        for chunk in chunks
    })

    formatted_sources = [f"{name} ({filename})" for name, filename in unique_sources]

    return {
        "answer": answer_text.strip(),
        "answer_html": convert_markdown_to_html(answer_text),
        "sources": formatted_sources,
        "context": context_snippets,
    }


markdown_converter = Markdown(extensions=['extra', 'sane_lists'])



def convert_markdown_to_html(text: str) -> str:
    """Convert returned markdown-ish response into safe HTML."""
    if not text:
        return ""

    normalized = text.replace('\r\n', '\n')
    # Ensure bullet and numbered lists render by inserting a blank line before them
    normalized = re.sub(r'(^[^\n]+\n)(?=\s*(?:[\*-]|\d+\.)\s)', r'\1\n', normalized, flags=re.MULTILINE)
    markdown_converter.reset()
    return markdown_converter.convert(normalized)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Query the CV RAG index.")
    parser.add_argument("question", help="Natural language question to ask about the CVs.")
    parser.add_argument("--top-k", type=int, default=6, help="Number of chunks to retrieve (default: 6).")
    args = parser.parse_args(list(argv) if argv is not None else None)

    result = answer_question(args.question, top_k=args.top_k)

    print("\n=== Answer ===")
    print(result["answer"])

    if result["sources"]:
        print("\nSources:")
        for source in result["sources"]:
            print(f"- {source}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
