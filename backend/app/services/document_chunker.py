import re
from dataclasses import dataclass
from typing import Iterable

from backend.app.services.document_loader import LoadedDocument

DEFAULT_CHUNK_SIZE = 1000
DEFAULT_CHUNK_OVERLAP = 150

_SENTENCE_END = re.compile(r"[.!?](?:[\"')\]]*)\s+")


@dataclass(frozen=True)
class DocumentChunk:
    text: str
    source_path: str
    document_name: str
    page_number: int | None
    chunk_index: int


def _find_chunk_end(text: str, start: int, target_end: int) -> int:
    if target_end == len(text):
        return target_end

    minimum_boundary = start + max(1, (target_end - start) // 2)
    section = text[start:target_end]
    sentence_boundaries = [
        start + match.end()
        for match in _SENTENCE_END.finditer(section)
        if start + match.end() >= minimum_boundary
    ]
    if sentence_boundaries:
        return sentence_boundaries[-1]

    whitespace_boundaries = [
        position + 1
        for position in range(minimum_boundary, target_end)
        if text[position].isspace()
    ]
    if whitespace_boundaries:
        return whitespace_boundaries[-1]

    return target_end


def _find_next_start(text: str, end: int, overlap: int) -> int:
    if overlap == 0:
        return end

    next_start = max(0, end - overlap)
    if next_start < end and not text[next_start].isspace():
        while next_start < end and not text[next_start].isspace():
            next_start += 1
    while next_start < end and text[next_start].isspace():
        next_start += 1
    return next_start


def chunk_documents(
    documents: Iterable[LoadedDocument],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[DocumentChunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")
    if overlap < 0:
        raise ValueError("overlap cannot be negative.")
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size.")

    chunks: list[DocumentChunk] = []
    for document in documents:
        if not document.text.strip():
            continue

        start = 0
        chunk_index = 0
        while start < len(document.text):
            target_end = min(start + chunk_size, len(document.text))
            end = _find_chunk_end(document.text, start, target_end)
            chunk_text = document.text[start:end].strip()

            if chunk_text:
                chunks.append(
                    DocumentChunk(
                        text=chunk_text,
                        source_path=document.source_path,
                        document_name=document.document_name,
                        page_number=document.page_number,
                        chunk_index=chunk_index,
                    )
                )
                chunk_index += 1

            if end >= len(document.text):
                break

            next_start = _find_next_start(document.text, end, overlap)
            if next_start <= start:
                next_start = end
            if next_start >= len(document.text):
                break
            start = next_start

    return chunks
