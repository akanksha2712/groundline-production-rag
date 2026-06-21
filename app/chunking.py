from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass(slots=True)
class ChunkDraft:
    chunk_id: str
    document_id: str
    document_title: str
    source: str
    section: str
    ordinal: int
    content: str


@dataclass(slots=True)
class ParsedDocument:
    document_id: str
    checksum: str
    filename: str
    title: str
    text: str


def parse_document(filename: str, data: bytes) -> ParsedDocument:
    suffix = Path(filename).suffix.lower()
    if suffix not in {".md", ".txt", ".pdf"}:
        raise ValueError("Only .md, .txt, and .pdf files are supported")
    if not data or len(data) > 10 * 1024 * 1024:
        raise ValueError("Document must be between 1 byte and 10 MB")

    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
    else:
        text = data.decode("utf-8", errors="replace")
    text = re.sub(r"\r\n?", "\n", text).strip()
    if len(text) < 40:
        raise ValueError("Document contains too little extractable text")

    checksum = hashlib.sha256(data).hexdigest()
    heading = re.search(r"^#\s+(.+)$", text, flags=re.MULTILINE)
    title = heading.group(1).strip() if heading else Path(filename).stem.replace("-", " ").title()
    return ParsedDocument(
        document_id=checksum[:20],
        checksum=checksum,
        filename=Path(filename).name,
        title=title[:180],
        text=text,
    )


def chunk_document(
    document: ParsedDocument, max_chars: int = 1100, overlap_chars: int = 160
) -> list[ChunkDraft]:
    if max_chars < 200 or overlap_chars >= max_chars:
        raise ValueError("Invalid chunk sizing")

    sections: list[tuple[str, str]] = []
    current_heading = document.title
    current_lines: list[str] = []
    for line in document.text.splitlines():
        match = re.match(r"^#{1,4}\s+(.+)$", line.strip())
        if match:
            if current_lines:
                sections.append((current_heading, "\n".join(current_lines).strip()))
            current_heading = match.group(1).strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_heading, "\n".join(current_lines).strip()))

    chunks: list[ChunkDraft] = []
    for section, body in sections:
        if not body:
            continue
        position = 0
        while position < len(body):
            end = min(position + max_chars, len(body))
            if end < len(body):
                boundary = max(body.rfind("\n\n", position, end), body.rfind(". ", position, end))
                if boundary > position + max_chars // 2:
                    end = boundary + 1
            content = re.sub(r"\n{3,}", "\n\n", body[position:end]).strip()
            if content:
                ordinal = len(chunks)
                chunks.append(
                    ChunkDraft(
                        chunk_id=f"{document.document_id}:{ordinal}",
                        document_id=document.document_id,
                        document_title=document.title,
                        source=document.filename,
                        section=section,
                        ordinal=ordinal,
                        content=content,
                    )
                )
            if end >= len(body):
                break
            position = max(end - overlap_chars, position + 1)
    return chunks

