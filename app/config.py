from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    return default if value is None else value.lower() in {"1", "true", "yes", "on"}


@dataclass(slots=True)
class Settings:
    demo_mode: bool = field(default_factory=lambda: _bool("DEMO_MODE", True))
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("DATA_DIR", "data")))
    openai_api_key: str | None = field(default_factory=lambda: os.getenv("OPENAI_API_KEY") or None)
    answer_model: str = field(default_factory=lambda: os.getenv("ANSWER_MODEL", "gpt-5.5"))
    embedding_model: str = field(
        default_factory=lambda: os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    )
    embedding_dimensions: int = field(
        default_factory=lambda: int(os.getenv("EMBEDDING_DIMENSIONS", "1536"))
    )
    retrieval_limit: int = field(default_factory=lambda: int(os.getenv("RETRIEVAL_LIMIT", "5")))
    min_relevance: float = field(
        default_factory=lambda: float(os.getenv("MIN_RELEVANCE", "0.28"))
    )
    grounding_threshold: float = field(
        default_factory=lambda: float(os.getenv("GROUNDING_THRESHOLD", "0.72"))
    )
    cache_ttl_seconds: int = field(
        default_factory=lambda: int(os.getenv("CACHE_TTL_SECONDS", "3600"))
    )
    qdrant_url: str | None = field(default_factory=lambda: os.getenv("QDRANT_URL") or None)
    qdrant_api_key: str | None = field(
        default_factory=lambda: os.getenv("QDRANT_API_KEY") or None
    )
    qdrant_collection: str = field(
        default_factory=lambda: os.getenv("QDRANT_COLLECTION", "groundline_docs")
    )
    input_cost_per_million: float = field(
        default_factory=lambda: float(os.getenv("INPUT_COST_PER_MILLION", "0"))
    )
    output_cost_per_million: float = field(
        default_factory=lambda: float(os.getenv("OUTPUT_COST_PER_MILLION", "0"))
    )
    embedding_cost_per_million: float = field(
        default_factory=lambda: float(os.getenv("EMBEDDING_COST_PER_MILLION", "0"))
    )

    @property
    def vector_dimensions(self) -> int:
        return 256 if self.demo_mode else self.embedding_dimensions

    @property
    def database_path(self) -> Path:
        return self.data_dir / "groundline.db"

    @property
    def qdrant_path(self) -> Path:
        return self.data_dir / "qdrant"

