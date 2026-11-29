from dataclasses import FrozenInstanceError

import pytest

from backend.app.services.document_chunker import (
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    DocumentChunk,
    chunk_documents,
)
from backend.app.services.document_loader import LoadedDocument


def make_document(
    text: str,
    *,
    source_path: str = "guide.txt",
    document_name: str = "guide.txt",
    page_number: int | None = None,
) -> LoadedDocument:
    return LoadedDocument(
        text=text,
        source_path=source_path,
        document_name=document_name,
        page_number=page_number,
    )


def test_default_chunk_settings() -> None:
    assert DEFAULT_CHUNK_SIZE == 1000
    assert DEFAULT_CHUNK_OVERLAP == 150


def test_short_text_produces_one_chunk_with_metadata() -> None:
    document = make_document(
        "A short onboarding guide.",
        source_path="engineering/guide.md",
        document_name="guide.md",
    )

    chunks = chunk_documents([document])

    assert chunks == [
        DocumentChunk(
            text="A short onboarding guide.",
            source_path="engineering/guide.md",
            document_name="guide.md",
            page_number=None,
            chunk_index=0,
        )
    ]
    with pytest.raises(FrozenInstanceError):
        chunks[0].text = "changed"  # type: ignore[misc]


def test_long_text_produces_multiple_chunks_within_configured_size() -> None:
    document = make_document("word " * 40)

    chunks = chunk_documents([document], chunk_size=30, overlap=5)

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 30 for chunk in chunks)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))


def test_chunks_retain_overlapping_content_near_configured_amount() -> None:
    text = " ".join(f"word{index:02d}" for index in range(30))
    chunks = chunk_documents([make_document(text)], chunk_size=40, overlap=12)

    source_ranges = []
    search_from = 0
    for chunk in chunks:
        chunk_start = text.find(chunk.text, search_from)
        assert chunk_start >= 0
        chunk_end = chunk_start + len(chunk.text)
        source_ranges.append((chunk_start, chunk_end))
        search_from = chunk_start + 1

    for (_, previous_end), (following_start, _) in zip(source_ranges, source_ranges[1:]):
        overlap_length = previous_end - following_start
        assert 1 <= overlap_length <= 12


def test_sentence_boundary_is_preferred_when_near_chunk_limit() -> None:
    document = make_document("First sentence. Second sentence. Third sentence.")

    chunks = chunk_documents([document], chunk_size=30, overlap=5)

    assert chunks[0].text == "First sentence."
    assert chunks[1].text.startswith("Second sentence.")


def test_chunk_boundaries_do_not_split_words_when_whitespace_is_available() -> None:
    document = make_document("alpha beta gamma delta epsilon zeta eta theta")

    chunks = chunk_documents([document], chunk_size=18, overlap=4)

    assert len(chunks) > 1
    source_words = set(document.text.split())
    for chunk in chunks:
        assert chunk.text.split()
        assert set(chunk.text.split()) <= source_words


def test_text_without_punctuation_uses_whitespace_boundaries() -> None:
    document = make_document("word " * 20)

    chunks = chunk_documents([document], chunk_size=25, overlap=5)

    assert len(chunks) > 1
    assert all(chunk.text.split() for chunk in chunks)
    assert all(len(chunk.text) <= 25 for chunk in chunks)


def test_very_long_unbroken_text_finishes_and_respects_maximum_size() -> None:
    document = make_document("x" * 103)

    chunks = chunk_documents([document], chunk_size=10, overlap=3)

    assert len(chunks) == 11
    assert all(0 < len(chunk.text) <= 10 for chunk in chunks)
    assert "".join(chunk.text for chunk in chunks) == "x" * 103


@pytest.mark.parametrize("text", ["", "  \n\t  "])
def test_empty_or_whitespace_only_text_is_skipped(text: str) -> None:
    assert chunk_documents([make_document(text)]) == []


def test_pdf_pages_are_not_combined_and_indexes_restart_for_each_page() -> None:
    documents = [
        make_document("Page one: " + "first " * 8, source_path="handbook.pdf", document_name="handbook.pdf", page_number=1),
        make_document("Page two: " + "second " * 8, source_path="handbook.pdf", document_name="handbook.pdf", page_number=2),
    ]

    chunks = chunk_documents(documents, chunk_size=24, overlap=5)

    page_one_chunks = [chunk for chunk in chunks if chunk.page_number == 1]
    page_two_chunks = [chunk for chunk in chunks if chunk.page_number == 2]
    assert page_one_chunks and page_two_chunks
    assert [chunk.chunk_index for chunk in page_one_chunks] == list(
        range(len(page_one_chunks))
    )
    assert [chunk.chunk_index for chunk in page_two_chunks] == list(
        range(len(page_two_chunks))
    )
    assert all("second" not in chunk.text for chunk in page_one_chunks)
    assert all("first" not in chunk.text for chunk in page_two_chunks)


def test_indexes_restart_for_each_input_record_and_are_deterministic() -> None:
    documents = [
        make_document("one two three four five six", source_path="first.txt"),
        make_document("red blue green yellow orange", source_path="second.txt"),
    ]

    first_run = chunk_documents(documents, chunk_size=10, overlap=2)
    second_run = chunk_documents(documents, chunk_size=10, overlap=2)

    assert first_run == second_run
    for source_path in {chunk.source_path for chunk in first_run}:
        source_chunks = [chunk for chunk in first_run if chunk.source_path == source_path]
        assert [chunk.chunk_index for chunk in source_chunks] == list(
            range(len(source_chunks))
        )


def test_exact_chunk_size_boundary_produces_one_chunk() -> None:
    text = "0123456789"

    chunks = chunk_documents([make_document(text)], chunk_size=len(text), overlap=2)

    assert len(chunks) == 1
    assert chunks[0].text == text


@pytest.mark.parametrize("chunk_size", [0, -1])
def test_nonpositive_chunk_size_raises_value_error(chunk_size: int) -> None:
    with pytest.raises(ValueError, match="chunk_size must be positive"):
        chunk_documents([make_document("text")], chunk_size=chunk_size)


def test_negative_overlap_raises_value_error() -> None:
    with pytest.raises(ValueError, match="overlap cannot be negative"):
        chunk_documents([make_document("text")], chunk_size=10, overlap=-1)


@pytest.mark.parametrize("overlap", [10, 11])
def test_overlap_must_be_smaller_than_chunk_size(overlap: int) -> None:
    with pytest.raises(ValueError, match="overlap must be smaller"):
        chunk_documents([make_document("text")], chunk_size=10, overlap=overlap)
