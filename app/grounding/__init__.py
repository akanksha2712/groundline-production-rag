from __future__ import annotations

import re
from dataclasses import dataclass

from ..models import RetrievedChunk


@dataclass(slots=True)
class GroundingResult:
    grounded: bool
    score: float
    unsupported_claims: list[str]
    valid_keys: list[str]


def evaluate_grounding(
    answer: str,
    citation_keys: list[str],
    chunks: list[RetrievedChunk],
    threshold: float,
) -> GroundingResult:
    source_map = {f"S{index}": chunk for index, chunk in enumerate(chunks, start=1)}
    valid_keys = [key for key in citation_keys if key in source_map]
    references_validity = len(set(valid_keys)) / max(1, len(set(citation_keys)))

    # Attach citations written after punctuation to the claim immediately before them.
    normalized_answer = re.sub(r"([.!?])\s+(\[S\d+\])", r" \2\1", answer)
    claims = [
        claim.strip()
        for claim in re.split(r"(?<=[.!?])\s+|\n+", normalized_answer)
        if len(re.findall(r"\w+", claim)) >= 5
    ]
    supported = 0
    unsupported: list[str] = []
    for claim in claims:
        claim_keys = [key for key in re.findall(r"\[(S\d+)\]", claim) if key in source_map]
        clean_claim = re.sub(r"\[S\d+\]", "", claim)
        claim_terms = set(re.findall(r"[a-z0-9]{4,}", clean_claim.lower()))
        lexical_support = 0.0
        for key in claim_keys:
            source_terms = set(re.findall(r"[a-z0-9]{4,}", source_map[key].content.lower()))
            lexical_support = max(
                lexical_support, len(claim_terms & source_terms) / max(1, len(claim_terms))
            )
        if claim_keys and lexical_support >= 0.18:
            supported += 1
        else:
            unsupported.append(clean_claim.strip())

    coverage = supported / max(1, len(claims))
    relevance = max(0.0, min(1.0, chunks[0].score if chunks else 0.0))
    score = round(0.45 * references_validity + 0.35 * coverage + 0.20 * relevance, 3)
    return GroundingResult(
        grounded=bool(claims) and score >= threshold and not unsupported,
        score=score,
        unsupported_claims=unsupported,
        valid_keys=list(dict.fromkeys(valid_keys)),
    )


__all__ = ["GroundingResult", "evaluate_grounding"]

