from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

from qdrant_client import QdrantClient, models

from .chunking import ChunkDraft
from .models import RetrievedChunk


class VectorStore:
    def __init__(
        self,
        collection: str,
        dimensions: int,
        path: Path | None = None,
        url: str | None = None,
        api_key: str | None = None,
    ):
        self.collection = collection
        self.dimensions = dimensions
        self.client = (
            QdrantClient(url=url, api_key=api_key, timeout=10)
            if url
            else QdrantClient(path=str(path))
        )

    async def initialize(self) -> None:
        def setup() -> None:
            if not self.client.collection_exists(self.collection):
                self.client.create_collection(
                    collection_name=self.collection,
                    vectors_config=models.VectorParams(
                        size=self.dimensions, distance=models.Distance.COSINE
                    ),
                )

        await asyncio.to_thread(setup)

    async def upsert(self, chunks: list[ChunkDraft], vectors: list[list[float]]) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("Chunk and vector counts do not match")

        def write() -> None:
            document_id = chunks[0].document_id
            self.client.delete(
                collection_name=self.collection,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="document_id", match=models.MatchValue(value=document_id)
                            )
                        ]
                    )
                ),
                wait=True,
            )
            points = [
                models.PointStruct(
                    id=str(uuid.uuid5(uuid.NAMESPACE_URL, chunk.chunk_id)),
                    vector=vector,
                    payload={
                        "chunk_id": chunk.chunk_id,
                        "document_id": chunk.document_id,
                        "document_title": chunk.document_title,
                        "source": chunk.source,
                        "section": chunk.section,
                        "ordinal": chunk.ordinal,
                        "content": chunk.content,
                    },
                )
                for chunk, vector in zip(chunks, vectors, strict=True)
            ]
            self.client.upsert(collection_name=self.collection, points=points, wait=True)

        await asyncio.to_thread(write)

    async def search(self, vector: list[float], limit: int) -> list[RetrievedChunk]:
        def query() -> list[RetrievedChunk]:
            result = self.client.query_points(
                collection_name=self.collection,
                query=vector,
                limit=limit,
                with_payload=True,
            )
            chunks: list[RetrievedChunk] = []
            for point in result.points:
                payload = point.payload or {}
                chunks.append(
                    RetrievedChunk(
                        chunk_id=str(payload["chunk_id"]),
                        document_id=str(payload["document_id"]),
                        document_title=str(payload["document_title"]),
                        source=str(payload["source"]),
                        content=str(payload["content"]),
                        section=str(payload.get("section", "")),
                        ordinal=int(payload.get("ordinal", 0)),
                        score=float(point.score),
                    )
                )
            return chunks

        return await asyncio.to_thread(query)

