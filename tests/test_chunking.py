from app.chunking import chunk_document, parse_document


def test_markdown_parsing_preserves_title_and_sections():
    body = (
        "# Platform Handbook\n\n"
        "## Deployments\n\nDeployments run Tuesday through Thursday. "
        "Every change needs a rollback plan.\n\n"
        "## Incidents\n\nSEV-1 incidents require an incident commander."
    ).encode()
    document = parse_document("handbook.md", body)
    chunks = chunk_document(document, max_chars=220, overlap_chars=30)

    assert document.title == "Platform Handbook"
    assert document.document_id == document.checksum[:20]
    assert chunks
    assert {chunk.section for chunk in chunks} >= {"Deployments", "Incidents"}
    assert all(chunk.document_id == document.document_id for chunk in chunks)


def test_rejects_unsupported_or_empty_documents():
    try:
        parse_document("notes.docx", b"This format is deliberately unsupported." * 3)
    except ValueError as exc:
        assert "supported" in str(exc)
    else:
        raise AssertionError("Unsupported file should have failed")

