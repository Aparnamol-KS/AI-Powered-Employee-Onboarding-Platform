import hashlib
import json
import os
from pathlib import Path

import faiss
import numpy as np
import pytest

from backend.app.services.document_chunker import DocumentChunk
from backend.app.services.embedding_service import EMBEDDING_DIMENSION, MODEL_NAME, MODEL_REVISION
from backend.app.services.vector_store import (
    METADATA_FORMAT_VERSION,
    SearchResult,
    VectorStore,
    VectorStoreError,
)
from backend.app.services import vector_store as vector_store_module


class FakeEmbeddingService:
    model_name = MODEL_NAME
    model_revision = MODEL_REVISION

    def __init__(self, embeddings: np.ndarray | None = None) -> None:
        self.embeddings = embeddings
        self.query_embeddings: np.ndarray | None = None
        self.chunk_calls: list[list[DocumentChunk]] = []
        self.queries: list[str] = []

    def encode_chunks(self, chunks: list[DocumentChunk]) -> np.ndarray:
        self.chunk_calls.append(chunks)
        if self.embeddings is not None:
            return self.embeddings
        vectors = np.zeros((len(chunks), EMBEDDING_DIMENSION), dtype=np.float32)
        for row, chunk in enumerate(chunks):
            vector_index = int(chunk.text.rsplit("-", maxsplit=1)[-1])
            vectors[row, vector_index] = 1.0
        return vectors

    def encode_query(self, query: str) -> np.ndarray:
        self.queries.append(query)
        if self.query_embeddings is not None:
            return self.query_embeddings
        vector = np.zeros((1, EMBEDDING_DIMENSION), dtype=np.float32)
        vector[0, 0] = 1.0
        return vector


def make_chunk(index: int, *, page_number: int | None = None) -> DocumentChunk:
    return DocumentChunk(
        text=f"passage-{index}",
        source_path=f"guides/guide-{index}.md",
        document_name=f"guide-{index}.md",
        page_number=page_number,
        chunk_index=index,
    )


def make_store(
    tmp_path: Path,
    embeddings: np.ndarray | None = None,
) -> tuple[VectorStore, FakeEmbeddingService]:
    embedding_service = FakeEmbeddingService(embeddings)
    return VectorStore(tmp_path / "vector_store", embedding_service), embedding_service


def current_snapshot(store: VectorStore) -> Path:
    pointer = json.loads((store.index_dir / "current.json").read_text(encoding="utf-8"))
    return store.index_dir / pointer["snapshot"]


def write_snapshot(
    store: VectorStore,
    chunks: list[DocumentChunk],
    *,
    version: int = METADATA_FORMAT_VERSION,
    dimension: int = EMBEDDING_DIMENSION,
    metric: int = faiss.METRIC_INNER_PRODUCT,
    vector_count: int | None = None,
    index_dimension: int | None = None,
) -> None:
    snapshot = store.index_dir / "snapshot-test"
    snapshot.mkdir(parents=True)
    metadata = {
        "format_version": version,
        "dimension": dimension,
        "embedding": store._embedding_metadata(),
        "chunks": [VectorStore._chunk_to_dict(chunk) for chunk in chunks],
    }
    actual_index_dimension = index_dimension if index_dimension is not None else dimension
    index = faiss.IndexFlatIP(actual_index_dimension)
    count = len(chunks) if vector_count is None else vector_count
    if count:
        index.add(np.eye(count, actual_index_dimension, dtype=np.float32))
    if metric != faiss.METRIC_INNER_PRODUCT:
        index = faiss.IndexFlatL2(actual_index_dimension)
        if count:
            index.add(np.eye(count, actual_index_dimension, dtype=np.float32))
    faiss.write_index(index, str(snapshot / "index.faiss"))
    metadata["index_sha256"] = hashlib.sha256((snapshot / "index.faiss").read_bytes()).hexdigest()
    (snapshot / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    (store.index_dir / "current.json").write_text(
        json.dumps({"snapshot": snapshot.name}), encoding="utf-8"
    )


def test_builds_index_and_returns_ranked_results_with_metadata(tmp_path: Path) -> None:
    embeddings = np.zeros((3, EMBEDDING_DIMENSION), dtype=np.float32)
    embeddings[0, 0] = 1.0
    embeddings[1, 1] = 1.0
    embeddings[2, 0] = 0.5
    embeddings[2, 1] = np.sqrt(0.75)
    store, embedding_service = make_store(tmp_path, embeddings)
    chunks = [make_chunk(0), make_chunk(1), make_chunk(2, page_number=3)]

    store.build_index(chunks)
    results = store.search("question", top_k=3)

    assert embedding_service.chunk_calls == [chunks]
    assert embedding_service.queries == ["question"]
    assert [result.chunk for result in results] == [chunks[0], chunks[2], chunks[1]]
    assert [result.score for result in results] == pytest.approx([1.0, 0.5, 0.0])
    assert all(isinstance(result, SearchResult) for result in results)


def test_results_are_ordered_by_similarity_score(tmp_path: Path) -> None:
    store, embedding_service = make_store(tmp_path)
    embeddings = np.zeros((3, EMBEDDING_DIMENSION), dtype=np.float32)
    embeddings[0, 1] = 1.0
    embeddings[1, 0] = 0.6
    embeddings[1, 1] = 0.8
    embeddings[2, 0] = 1.0
    embedding_service.embeddings = embeddings
    store.build_index([make_chunk(i) for i in range(3)])

    results = store.search("question", top_k=3)

    assert [result.chunk.chunk_index for result in results] == [2, 1, 0]
    assert [result.score for result in results] == pytest.approx([1.0, 0.6, 0.0])


def test_save_and_load_preserve_chunks_and_search_results(tmp_path: Path) -> None:
    chunks = [make_chunk(0), make_chunk(1, page_number=4)]
    store, _ = make_store(tmp_path)
    store.build_index(chunks)
    store.save()

    loaded, _ = make_store(tmp_path)
    loaded.load()

    assert loaded.search("question", top_k=2) == [
        SearchResult(chunk=chunks[0], score=1.0),
        SearchResult(chunk=chunks[1], score=0.0),
    ]


def test_prepared_snapshot_is_not_active_until_atomic_activation(tmp_path: Path) -> None:
    store, _ = make_store(tmp_path)
    original = make_chunk(0)
    store.build_index([original])
    store.save()
    store.load()
    original_snapshot = store.current_snapshot()

    candidate, _ = make_store(tmp_path)
    replacement = make_chunk(1)
    candidate.build_index([replacement])
    prepared = candidate.prepare_snapshot()

    assert store.current_snapshot() == original_snapshot
    assert (store.index_dir / prepared / "metadata.json").is_file()

    store.activate_snapshot(prepared)
    assert store.current_snapshot() == prepared
    assert store.search("question")[0].chunk == replacement


def test_empty_index_build_and_search_return_empty_results(tmp_path: Path) -> None:
    store, embedding_service = make_store(tmp_path)

    store.build_index([])
    assert store.search("question") == []
    assert embedding_service.chunk_calls == []
    assert embedding_service.queries == []


def test_missing_persisted_pointer_raises_vector_store_error(tmp_path: Path) -> None:
    store, _ = make_store(tmp_path)

    with pytest.raises(VectorStoreError, match="Could not load a valid vector index") as exc_info:
        store.load()

    assert isinstance(exc_info.value.__cause__, FileNotFoundError)


def test_corrupt_metadata_raises_vector_store_error(tmp_path: Path) -> None:
    store, _ = make_store(tmp_path)
    store.index_dir.mkdir(parents=True)
    snapshot = store.index_dir / "snapshot-broken"
    snapshot.mkdir()
    (snapshot / "metadata.json").write_text("not json", encoding="utf-8")
    (store.index_dir / "current.json").write_text(
        json.dumps({"snapshot": snapshot.name}), encoding="utf-8"
    )

    with pytest.raises(VectorStoreError) as exc_info:
        store.load()
    assert isinstance(exc_info.value.__cause__, json.JSONDecodeError)


def test_missing_index_file_raises_vector_store_error(tmp_path: Path) -> None:
    store, _ = make_store(tmp_path)
    write_snapshot(store, [make_chunk(0)])
    current_snapshot(store).joinpath("index.faiss").unlink()

    with pytest.raises(VectorStoreError) as exc_info:
        store.load()
    assert exc_info.value.__cause__ is not None


def test_corrupted_faiss_index_raises_vector_store_error(tmp_path: Path) -> None:
    store, _ = make_store(tmp_path)
    write_snapshot(store, [make_chunk(0)])
    current_snapshot(store).joinpath("index.faiss").write_bytes(b"corrupted FAISS index")

    with pytest.raises(VectorStoreError, match="Could not load a valid vector index") as exc_info:
        store.load()

    assert exc_info.value.__cause__ is not None


@pytest.mark.parametrize(
    "version, metric, vector_count, error_text",
    [
        (METADATA_FORMAT_VERSION + 1, faiss.METRIC_INNER_PRODUCT, None, "version"),
        (METADATA_FORMAT_VERSION, faiss.METRIC_L2, None, "inner-product"),
        (METADATA_FORMAT_VERSION, faiss.METRIC_INNER_PRODUCT, 0, "contains 0 vectors"),
    ],
)
def test_load_rejects_invalid_version_metric_and_count(
    tmp_path: Path,
    version: int,
    metric: int,
    vector_count: int | None,
    error_text: str,
) -> None:
    store, _ = make_store(tmp_path)
    write_snapshot(
        store,
        [make_chunk(0)],
        version=version,
        metric=metric,
        vector_count=vector_count,
    )

    with pytest.raises(VectorStoreError, match=error_text):
        store.load()


def test_load_rejects_invalid_index_dimension(tmp_path: Path) -> None:
    store, _ = make_store(tmp_path)
    write_snapshot(store, [make_chunk(0)], index_dimension=10)

    with pytest.raises(VectorStoreError, match="dimension is 10"):
        store.load()


def test_load_rejects_invalid_metadata_structure(tmp_path: Path) -> None:
    store, _ = make_store(tmp_path)
    write_snapshot(store, [make_chunk(0)])
    metadata_path = current_snapshot(store) / "metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["chunks"][0]["document_name"] = 3
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(VectorStoreError, match="invalid text or source fields"):
        store.load()


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("format_version", 1.0, "version"),
        ("format_version", True, "version"),
        ("dimension", 384.0, "dimension"),
        ("dimension", True, "dimension"),
    ],
)
def test_metadata_version_and_dimension_require_integer_types(
    tmp_path: Path,
    field: str,
    value: object,
    message: str,
) -> None:
    store, _ = make_store(tmp_path)
    write_snapshot(store, [make_chunk(0)])
    metadata_path = current_snapshot(store) / "metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata[field] = value
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(VectorStoreError, match=message):
        store.load()


@pytest.mark.parametrize(
    "embeddings, expected_message",
    [
        (np.zeros((1, EMBEDDING_DIMENSION), dtype=np.float32), "shape"),
        (np.zeros((2, EMBEDDING_DIMENSION), dtype=np.float64), "dtype"),
        (np.full((2, EMBEDDING_DIMENSION), np.nan, dtype=np.float32), "non-finite"),
    ],
)
def test_build_rejects_invalid_embeddings(
    tmp_path: Path,
    embeddings: np.ndarray,
    expected_message: str,
) -> None:
    store, _ = make_store(tmp_path, embeddings)

    with pytest.raises(VectorStoreError, match=expected_message):
        store.build_index([make_chunk(0), make_chunk(1)])


def test_build_rejects_non_normalized_embeddings(tmp_path: Path) -> None:
    embeddings = np.zeros((2, EMBEDDING_DIMENSION), dtype=np.float32)
    embeddings[0, 0] = 0.5
    embeddings[1, 1] = 1.0
    store, _ = make_store(tmp_path, embeddings)

    with pytest.raises(VectorStoreError, match="approximately unit L2 norms"):
        store.build_index([make_chunk(0), make_chunk(1)])


def test_save_failure_keeps_previous_current_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, _ = make_store(tmp_path)
    store.build_index([make_chunk(0)])
    store.save()
    original_pointer = (store.index_dir / "current.json").read_bytes()
    original_snapshot = current_snapshot(store)

    store.build_index([make_chunk(1)])

    def fail_pointer_replace(source: str | Path, destination: str | Path) -> None:
        if Path(destination).name == "current.json":
            raise OSError("simulated pointer replacement failure")
        os_replace(source, destination)

    os_replace = os.replace
    monkeypatch.setattr("backend.app.services.vector_store.os.replace", fail_pointer_replace)
    with pytest.raises(VectorStoreError, match="Could not save vector index") as exc_info:
        store.save()

    assert isinstance(exc_info.value.__cause__, OSError)
    assert (store.index_dir / "current.json").read_bytes() == original_pointer
    assert list(store.index_dir.glob("snapshot-*")) == [original_snapshot]
    assert list(store.index_dir.glob(".current-*.tmp")) == []
    reloaded, _ = make_store(tmp_path)
    reloaded.load()
    assert reloaded.search("question")[0].chunk == make_chunk(0)
    assert original_snapshot.exists()


def test_invalid_faiss_result_indexes_are_excluded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, _ = make_store(tmp_path)
    store.build_index([make_chunk(0)])

    class FakeIndex:
        ntotal = 1

        def search(self, query: np.ndarray, top_k: int) -> tuple[np.ndarray, np.ndarray]:
            return np.array([[1.0, 0.5]], dtype=np.float32), np.array([[0, -1]])

    store._index = FakeIndex()

    assert store.search("question", top_k=2) == [SearchResult(make_chunk(0), 1.0)]


def test_invalid_query_embedding_is_rejected(tmp_path: Path) -> None:
    store, embedding_service = make_store(tmp_path)
    store.build_index([make_chunk(0)])
    embedding_service.query_embeddings = np.zeros(
        (1, EMBEDDING_DIMENSION), dtype=np.float64
    )

    with pytest.raises(VectorStoreError, match="query embeddings use dtype"):
        store.search("question")


def test_search_requires_positive_top_k_and_loaded_index(tmp_path: Path) -> None:
    store, _ = make_store(tmp_path)

    with pytest.raises(ValueError, match="top_k must be positive"):
        store.search("question", top_k=0)
    with pytest.raises(VectorStoreError, match="Build or load an index"):
        store.search("question")


def test_default_index_path_is_independent_of_current_working_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = Path(vector_store_module.__file__).resolve().parents[3]
    expected = expected / "data" / "vector_store"
    monkeypatch.chdir(tmp_path)

    store = VectorStore()

    assert vector_store_module.DEFAULT_INDEX_DIRECTORY == expected
    assert store.index_dir == expected


def test_load_rejects_snapshot_from_different_embedding_revision(tmp_path):
    store, embeddings = make_store(tmp_path)
    store.build_index([make_chunk(0)])
    store.save()

    embeddings.model_revision = "different-model-commit"
    with pytest.raises(VectorStoreError, match="embedding model or version is incompatible"):
        VectorStore(store.index_dir, embeddings).load()
