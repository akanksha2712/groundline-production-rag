from app.grounding import evaluate_grounding
from app.models import RetrievedChunk


def source(score=0.9):
    return RetrievedChunk(
        chunk_id="doc:0",
        document_id="doc",
        document_title="Operations",
        source="operations.md",
        content="Roll back when sustained error rates exceed three percent for ten minutes.",
        section="Rollback",
        ordinal=0,
        score=score,
    )


def test_grounded_claim_passes():
    result = evaluate_grounding(
        "Roll back when sustained error rates exceed three percent for ten minutes. [S1]",
        ["S1"],
        [source()],
        threshold=0.72,
    )
    assert result.grounded
    assert result.score >= 0.72
    assert result.valid_keys == ["S1"]


def test_unknown_citation_and_unsupported_claim_are_flagged():
    result = evaluate_grounding(
        "All Friday deployments are automatically approved. [S9]",
        ["S9"],
        [source()],
        threshold=0.72,
    )
    assert not result.grounded
    assert result.valid_keys == []
    assert result.unsupported_claims

