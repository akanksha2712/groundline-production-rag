from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

from .chunking import chunk_document, parse_document
from .config import Settings
from .database import Database
from .embeddings import DemoEmbeddingProvider, EmbeddingResult, OpenAIEmbeddingProvider
from .grounding import evaluate_grounding
from .llm import DemoGenerator, GenerationResult, OpenAIResponseGenerator
from .models import (
    AnswerResponse,
    Citation,
    DocumentInfo,
    IngestResponse,
    QueryMetrics,
    RetrievedChunk,
)
from .vector_store import VectorStore


class RagService:
    def __init__(self, settings: Settings, database: Database, vector_store: VectorStore, embedder, generator):
        self.settings = settings
        self.database = database
        self.vector_store = vector_store
        self.embedder = embedder
        self.generator = generator

    async def ingest(self, filename: str, data: bytes) -> IngestResponse:
        document = parse_document(filename, data)
        chunks = chunk_document(document)
        if not chunks:
            raise ValueError("No indexable chunks were produced")
        embedded: EmbeddingResult = await self.embedder.embed([chunk.content for chunk in chunks])
        await self.vector_store.upsert(chunks, embedded.vectors)
        info = DocumentInfo(
            id=document.document_id,
            filename=document.filename,
            title=document.title,
            chunk_count=len(chunks),
            created_at=datetime.now(timezone.utc),
        )
        self.database.save_document(info, document.checksum)
        return IngestResponse(document=info, embedding_tokens=embedded.tokens)

    async def ingest_paths(self, paths: list[Path]) -> None:
        for path in paths:
            await self.ingest(path.name, path.read_bytes())

    async def ask(self, question: str) -> AnswerResponse:
        started = perf_counter()
        normalized = " ".join(question.lower().split())
        cache_key = hashlib.sha256(normalized.encode()).hexdigest()
        cached = self.database.cache_get(cache_key)
        if cached:
            response = self._cached_response(cached, round((perf_counter() - started) * 1000))
            self._record(question, response)
            return response

        retrieval_started = perf_counter()
        query_embedding: EmbeddingResult = await self.embedder.embed([question])
        chunks = await self.vector_store.search(
            query_embedding.vectors[0], self.settings.retrieval_limit
        )
        retrieval_ms = round((perf_counter() - retrieval_started) * 1000)
        minimum = 0.06 if self.settings.demo_mode else self.settings.min_relevance

        if not chunks or chunks[0].score < minimum:
            response = self._abstention(
                question,
                chunks,
                query_embedding.tokens,
                retrieval_ms,
                round((perf_counter() - started) * 1000),
            )
            self._record(question, response)
            return response

        generation_started = perf_counter()
        generated: GenerationResult = await self.generator.generate(question, chunks)
        generation_ms = round((perf_counter() - generation_started) * 1000)
        grounding = evaluate_grounding(
            generated.answer,
            generated.citation_keys,
            chunks,
            self.settings.grounding_threshold,
        )
        citations = self._citations(chunks, grounding.valid_keys)
        cost = self._cost(
            generated.input_tokens,
            generated.output_tokens,
            query_embedding.tokens,
        )
        warning = None
        if not grounding.grounded:
            warning = (
                "Grounding checks found unsupported or weakly supported claims. "
                "Review the cited passages before relying on this answer."
            )
        response = AnswerResponse(
            query_id=uuid.uuid4().hex,
            answer=generated.answer,
            citations=citations,
            grounded=grounding.grounded,
            grounding_score=grounding.score,
            warning=warning,
            metrics=QueryMetrics(
                latency_ms=round((perf_counter() - started) * 1000),
                retrieval_ms=retrieval_ms,
                generation_ms=generation_ms,
                input_tokens=generated.input_tokens,
                output_tokens=generated.output_tokens,
                embedding_tokens=query_embedding.tokens,
                estimated_cost_usd=cost,
                cache_hit=False,
                model=generated.model,
            ),
        )
        self.database.cache_set(
            cache_key,
            response.model_dump(mode="json"),
            datetime.now(timezone.utc) + timedelta(seconds=self.settings.cache_ttl_seconds),
        )
        self._record(question, response)
        return response

    def _cached_response(self, payload: dict[str, Any], latency_ms: int) -> AnswerResponse:
        original = AnswerResponse.model_validate(payload)
        original.query_id = uuid.uuid4().hex
        original.metrics = QueryMetrics(
            latency_ms=latency_ms,
            retrieval_ms=0,
            generation_ms=0,
            input_tokens=0,
            output_tokens=0,
            embedding_tokens=0,
            estimated_cost_usd=0,
            cache_hit=True,
            model=original.metrics.model,
        )
        return original

    def _abstention(
        self,
        question: str,
        chunks: list[RetrievedChunk],
        embedding_tokens: int,
        retrieval_ms: int,
        latency_ms: int,
    ) -> AnswerResponse:
        answer = (
            "I don’t have enough relevant evidence in the indexed documents to answer that safely. "
            "Try rephrasing the question or upload a document that covers this topic."
        )
        return AnswerResponse(
            query_id=uuid.uuid4().hex,
            answer=answer,
            citations=[],
            grounded=True,
            grounding_score=1.0,
            warning="The system abstained because retrieval confidence was below the threshold.",
            metrics=QueryMetrics(
                latency_ms=latency_ms,
                retrieval_ms=retrieval_ms,
                generation_ms=0,
                input_tokens=0,
                output_tokens=0,
                embedding_tokens=embedding_tokens,
                estimated_cost_usd=self._cost(0, 0, embedding_tokens),
                cache_hit=False,
                model="abstention-policy",
            ),
        )

    @staticmethod
    def _citations(chunks: list[RetrievedChunk], valid_keys: list[str]) -> list[Citation]:
        citations: list[Citation] = []
        for key in valid_keys:
            index = int(key[1:]) - 1
            if 0 <= index < len(chunks):
                chunk = chunks[index]
                citations.append(
                    Citation(
                        key=key,
                        document_id=chunk.document_id,
                        document_title=chunk.document_title,
                        source=chunk.source,
                        excerpt=chunk.content[:500],
                        score=round(chunk.score, 3),
                    )
                )
        return citations

    def _cost(self, input_tokens: int, output_tokens: int, embedding_tokens: int) -> float:
        total = (
            input_tokens * self.settings.input_cost_per_million
            + output_tokens * self.settings.output_cost_per_million
            + embedding_tokens * self.settings.embedding_cost_per_million
        ) / 1_000_000
        return round(total, 8)

    def _record(self, question: str, response: AnswerResponse) -> None:
        self.database.record_query(
            {
                "id": response.query_id,
                "question": question,
                "answer": response.answer,
                "citations": [item.model_dump(mode="json") for item in response.citations],
                "grounded": response.grounded,
                "grounding_score": response.grounding_score,
                "latency_ms": response.metrics.latency_ms,
                "input_tokens": response.metrics.input_tokens,
                "output_tokens": response.metrics.output_tokens,
                "embedding_tokens": response.metrics.embedding_tokens,
                "estimated_cost_usd": response.metrics.estimated_cost_usd,
                "cache_hit": response.metrics.cache_hit,
                "model": response.metrics.model,
            }
        )


def build_rag_service(settings: Settings, database: Database, vector_store: VectorStore, client):
    if settings.demo_mode:
        embedder = DemoEmbeddingProvider(settings.vector_dimensions)
        generator = DemoGenerator()
    else:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required when DEMO_MODE=false")
        embedder = OpenAIEmbeddingProvider(
            client,
            settings.openai_api_key,
            settings.embedding_model,
            settings.embedding_dimensions,
        )
        generator = OpenAIResponseGenerator(
            client, settings.openai_api_key, settings.answer_model
        )
    return RagService(settings, database, vector_store, embedder, generator)

