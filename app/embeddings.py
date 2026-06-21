from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass

import httpx


@dataclass(slots=True)
class EmbeddingResult:
    vectors: list[list[float]]
    tokens: int


class DemoEmbeddingProvider:
    model = "local-hash-embedding"

    def __init__(self, dimensions: int = 256):
        self.dimensions = dimensions

    async def embed(self, texts: list[str]) -> EmbeddingResult:
        vectors = [self._vector(text) for text in texts]
        tokens = sum(max(1, len(text.split())) for text in texts)
        return EmbeddingResult(vectors=vectors, tokens=tokens)

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        words = re.findall(r"[a-z0-9]{2,}", text.lower())
        for word in words:
            digest = hashlib.blake2b(word.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


class OpenAIEmbeddingProvider:
    def __init__(
        self, client: httpx.AsyncClient, api_key: str, model: str, dimensions: int
    ):
        self.client = client
        self.api_key = api_key
        self.model = model
        self.dimensions = dimensions

    async def embed(self, texts: list[str]) -> EmbeddingResult:
        response = await self.client.post(
            "https://api.openai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "input": texts,
                "encoding_format": "float",
                "dimensions": self.dimensions,
            },
        )
        response.raise_for_status()
        payload = response.json()
        ordered = sorted(payload["data"], key=lambda item: item["index"])
        return EmbeddingResult(
            vectors=[item["embedding"] for item in ordered],
            tokens=int(payload.get("usage", {}).get("total_tokens", 0)),
        )

