from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DocumentInfo(BaseModel):
    id: str
    filename: str
    title: str
    chunk_count: int
    created_at: datetime


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1200)


class Citation(BaseModel):
    key: str
    document_id: str
    document_title: str
    source: str
    excerpt: str
    score: float


class QueryMetrics(BaseModel):
    latency_ms: int
    retrieval_ms: int
    generation_ms: int
    input_tokens: int
    output_tokens: int
    embedding_tokens: int
    estimated_cost_usd: float
    cache_hit: bool
    model: str


class AnswerResponse(BaseModel):
    query_id: str
    answer: str
    citations: list[Citation]
    grounded: bool
    grounding_score: float
    warning: str | None = None
    metrics: QueryMetrics


class FeedbackRequest(BaseModel):
    query_id: str
    rating: Literal["helpful", "unhelpful"]
    comment: str = Field(default="", max_length=1000)


class FeedbackResponse(BaseModel):
    accepted: bool = True


class Analytics(BaseModel):
    document_count: int = 0
    query_count: int = 0
    average_latency_ms: int = 0
    cache_hit_rate: float = 0
    average_grounding_score: float = 0
    helpful_rate: float | None = None
    total_estimated_cost_usd: float = 0


class IngestResponse(BaseModel):
    document: DocumentInfo
    embedding_tokens: int


class RetrievedChunk(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    source: str
    content: str
    section: str
    ordinal: int
    score: float

