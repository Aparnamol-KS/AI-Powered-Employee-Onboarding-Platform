import sys
from types import ModuleType
from typing import Any, Callable

import numpy as np
import pytest

from backend.app.services.document_chunker import DocumentChunk
from backend.app.services.embedding_service import (
    BATCH_SIZE,
    EMBEDDING_DIMENSION,
    MODEL_NAME,
    MODEL_REVISION,
    QUERY_INSTRUCTION,
    EmbeddingService,
    EmbeddingServiceError,
)


class FakeSentenceTransformer:
    def __init__(self, model_name: str, device: str, revision: str | None = None) -> None:
        self.model_name = model_name
        self.device = device
        self.revision = revision
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def encode(self, texts: list[str], **kwargs: Any) -> np.ndarray:
        self.calls.append((texts, kwargs))
        rows = []
        for text in texts:
            if text.startswith(QUERY_INSTRUCTION):
                vector_index = 0
            elif "vector-" in text:
                vector_index = int(text.rsplit("vector-", maxsplit=1)[-1]) % EMBEDDING_DIMENSION
            else:
                vector_index = 5
            vector = np.zeros(EMBEDDING_DIMENSION, dtype=np.float64)
            vector[vector_index] = 1.0
            rows.append(vector)
        return np.asarray(rows)


def install_fake_sentence_transformer(
    monkeypatch: pytest.MonkeyPatch,
    constructor: Callable[..., Any],
) -> None:
    fake_module = ModuleType("sentence_transformers")
    fake_module.SentenceTransformer = constructor
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_module)


def make_chunk(text: str, chunk_index: int) -> DocumentChunk:
    return DocumentChunk(
        text=text,
        source_path="engineering/guide.md",
        document_name="guide.md",
        page_number=2,
        chunk_index=chunk_index,
    )


def assert_normalized(embeddings: np.ndarray) -> None:
    np.testing.assert_allclose(np.linalg.norm(embeddings, axis=1), 1.0)


def test_model_loads_lazily_and_is_reused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    constructed: list[FakeSentenceTransformer] = []

    def factory(model_name: str, device: str, revision: str | None = None) -> FakeSentenceTransformer:
        model = FakeSentenceTransformer(model_name, device, revision)
        constructed.append(model)
        return model

    install_fake_sentence_transformer(monkeypatch, factory)
    service = EmbeddingService()

    assert constructed == []
    service.encode_chunks([make_chunk("vector-1", 0)])
    service.encode_query("A question")

    assert len(constructed) == 1
    assert len(constructed[0].calls) == 2


def test_model_id_and_cpu_device_are_used(monkeypatch: pytest.MonkeyPatch) -> None:
    constructed: list[FakeSentenceTransformer] = []

    def factory(model_name: str, device: str, revision: str | None = None) -> FakeSentenceTransformer:
        model = FakeSentenceTransformer(model_name, device, revision)
        constructed.append(model)
        return model

    install_fake_sentence_transformer(monkeypatch, factory)
    EmbeddingService().encode_chunks([make_chunk("vector-1", 0)])

    assert constructed[0].model_name == MODEL_NAME
    assert constructed[0].device == "cpu"
    assert constructed[0].revision == MODEL_REVISION


def test_chunk_encoding_arguments_shape_dtype_and_normalization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_fake_sentence_transformer(monkeypatch, FakeSentenceTransformer)
    chunks = [make_chunk("vector-1", 0), make_chunk("vector-2", 1)]
    original_metadata = [
        (chunk.source_path, chunk.document_name, chunk.page_number, chunk.chunk_index)
        for chunk in chunks
    ]

    service = EmbeddingService()
    embeddings = service.encode_chunks(chunks)

    assert embeddings.shape == (2, EMBEDDING_DIMENSION)
    assert embeddings.dtype == np.float32
    assert_normalized(embeddings)
    assert [
        (chunk.source_path, chunk.document_name, chunk.page_number, chunk.chunk_index)
        for chunk in chunks
    ] == original_metadata

    fake_calls = service._model.calls
    assert fake_calls[0][0] == ["vector-1", "vector-2"]
    assert fake_calls[0][1] == {
        "batch_size": BATCH_SIZE,
        "normalize_embeddings": True,
        "convert_to_numpy": True,
        "show_progress_bar": False,
    }


def test_embedding_rows_follow_input_chunk_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_fake_sentence_transformer(monkeypatch, FakeSentenceTransformer)
    chunks = [make_chunk("vector-7", 0), make_chunk("vector-3", 1)]

    embeddings = EmbeddingService().encode_chunks(chunks)

    assert np.argmax(embeddings, axis=1).tolist() == [7, 3]


def test_query_is_trimmed_prefixed_and_returns_one_normalized_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_fake_sentence_transformer(monkeypatch, FakeSentenceTransformer)
    service = EmbeddingService()

    embedding = service.encode_query("  How do I request access?  ")

    assert embedding.shape == (1, EMBEDDING_DIMENSION)
    assert embedding.dtype == np.float32
    assert_normalized(embedding)
    assert service._model.calls[0][0] == [
        QUERY_INSTRUCTION + "How do I request access?"
    ]


def test_query_instruction_is_not_added_to_document_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_fake_sentence_transformer(monkeypatch, FakeSentenceTransformer)
    service = EmbeddingService()

    service.encode_chunks([make_chunk("A passage about access.", 0)])

    encoded_text = service._model.calls[0][0][0]
    assert encoded_text == "A passage about access."
    assert not encoded_text.startswith(QUERY_INSTRUCTION)


def test_empty_chunk_list_returns_empty_array_without_loading_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    constructions = 0

    def factory(model_name: str, device: str, revision: str | None = None) -> FakeSentenceTransformer:
        nonlocal constructions
        constructions += 1
        return FakeSentenceTransformer(model_name, device, revision)

    install_fake_sentence_transformer(monkeypatch, factory)

    embeddings = EmbeddingService().encode_chunks([])

    assert embeddings.shape == (0, EMBEDDING_DIMENSION)
    assert embeddings.dtype == np.float32
    assert constructions == 0


def test_blank_query_is_rejected_without_loading_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    constructions = 0

    def factory(model_name: str, device: str, revision: str | None = None) -> FakeSentenceTransformer:
        nonlocal constructions
        constructions += 1
        return FakeSentenceTransformer(model_name, device, revision)

    install_fake_sentence_transformer(monkeypatch, factory)

    with pytest.raises(ValueError, match="query must not be empty"):
        EmbeddingService().encode_query(" \n\t ")
    assert constructions == 0


def test_model_loading_failure_is_wrapped_and_chained(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_error = RuntimeError("model files unavailable")

    def fail_loading(model_name: str, device: str, revision: str | None = None) -> None:
        raise original_error

    install_fake_sentence_transformer(monkeypatch, fail_loading)

    with pytest.raises(EmbeddingServiceError, match="Could not load embedding model") as exc_info:
        EmbeddingService().encode_query("a question")

    assert exc_info.value.__cause__ is original_error


def test_encoding_failure_is_wrapped_and_chained(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FailingModel(FakeSentenceTransformer):
        def encode(self, texts: list[str], **kwargs: Any) -> np.ndarray:
            raise RuntimeError("inference failed")

    install_fake_sentence_transformer(monkeypatch, FailingModel)

    with pytest.raises(EmbeddingServiceError, match="Could not encode document chunks") as exc_info:
        EmbeddingService().encode_chunks([make_chunk("vector-1", 0)])

    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert str(exc_info.value.__cause__) == "inference failed"


def test_unexpected_embedding_shape_raises_service_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class WrongShapeModel(FakeSentenceTransformer):
        def encode(self, texts: list[str], **kwargs: Any) -> np.ndarray:
            return np.zeros((len(texts), 10), dtype=np.float64)

    install_fake_sentence_transformer(monkeypatch, WrongShapeModel)

    with pytest.raises(EmbeddingServiceError, match=r"expected \(1, 384\)"):
        EmbeddingService().encode_query("a question")
