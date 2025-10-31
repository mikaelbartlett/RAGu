import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator, Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.ingest import ensure_ingestion_on_startup
from backend.query import answer_question


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await ensure_ingestion_on_startup()
    yield


app = FastAPI(title="Résumé Analyst’s Grounded utility", lifespan=lifespan)

allowed_origins = [
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


class ChatHistoryEntry(BaseModel):
    role: Literal["user", "assistant"] = Field(..., description="Speaker role for each turn.")
    content: str = Field(..., min_length=1, description="Chat message content.")


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, description="User question about the CV corpus.")
    top_k: int = Field(6, ge=1, le=20, description="Number of chunks to retrieve for grounding.")
    history: list[ChatHistoryEntry] | None = Field(
        default=None,
        description="Optional prior conversation turns to maintain context.",
    )


class ChatResponse(BaseModel):
    answer: str
    answer_html: str
    sources: list[str]
    context: list[str]


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    history_payload = [entry.model_dump() for entry in request.history] if request.history else []
    result = await asyncio.to_thread(
        answer_question,
        request.question,
        request.top_k,
        history_payload,
    )
    return ChatResponse(**result)
