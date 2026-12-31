import hashlib
import json
import os
import shutil
import tempfile
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import faiss
import numpy as np

from backend.app.services.document_chunker import DocumentChunk
from backend.app.services.embedding_service import (
    EMBEDDING_DIMENSION,
    EmbeddingService,
    QUERY_INSTRUCTION,
)

METADATA_FORMAT_VERSION = 2
MANAGED_SNAPSHOT_PREFIX = "snapshot-managed-"
MANAGED_TEMP_PREFIX = ".snapshot-managed-tmp-"
DEFAULT_INDEX_DIRECTORY = Path(__file__).resolve().parents[3] / "data" / "vector_store"


def sync_directory(path: Path) -> None:
    """Flush directory entries on platforms with directory descriptors."""
    if hasattr(os, "O_DIRECTORY"):
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


@dataclass(frozen=True)
class SearchResult:
    chunk: DocumentChunk
    score: float


class VectorStoreError(RuntimeError):
    """Raised when a vector index cannot be built, loaded, saved, or searched."""


class VectorStore:
    def __init__(
        self,
        index_dir: Path | None = None,
        embedding_service: EmbeddingService | None = None,
    ) -> None:
        self.index_dir = (index_dir or DEFAULT_INDEX_DIRECTORY).resolve()
        self.embedding_service = embedding_service or EmbeddingService()
        self._index: Any | None = None
        self._chunks: list[DocumentChunk] = []
        self._loaded_snapshot_name: str | None = None
        self._loaded_from_disk = False
        self._state_lock = threading.RLock()
        self._open_generation: tuple[str, VectorStore] | None = None

    def build_index(self, chunks: list[DocumentChunk]) -> None:
        if chunks:
            try:
                embeddings = self.embedding_service.encode_chunks(chunks)
            except Exception as exc:
                raise VectorStoreError("Could not generate document embeddings.") from exc
            self._validate_embeddings(embeddings, len(chunks), "document")
        else:
            embeddings = np.empty((0, EMBEDDING_DIMENSION), dtype=np.float32)

        try:
            index = faiss.IndexFlatIP(EMBEDDING_DIMENSION)
            if len(chunks):
                index.add(embeddings)
        except Exception as exc:
            raise VectorStoreError("Could not build the FAISS index.") from exc

        with self._state_lock:
            self._index = index
            self._chunks = list(chunks)
            self._loaded_from_disk = False

    def save(self) -> None:
        snapshot_name: str | None = None
        try:
            snapshot_name = self.prepare_snapshot()
            self.activate_snapshot(snapshot_name)
        except VectorStoreError as exc:
            if snapshot_name is not None:
                # This snapshot was created by this save call and was never
                # activated. The existing current pointer remains untouched.
                shutil.rmtree(self.index_dir / snapshot_name, ignore_errors=True)

            cause = exc.__cause__ or exc
            raise VectorStoreError(
                f"Could not save vector index under {self.index_dir}: {cause}"
            ) from cause

    def prepare_snapshot(self, *, managed: bool = False) -> str:
        """Write a complete immutable snapshot without changing the active index."""
        if self._index is None:
            raise VectorStoreError("Build or load an index before saving it.")

        temporary_directory: Path | None = None
        try:
            self.index_dir.mkdir(parents=True, exist_ok=True)
            snapshot_id = uuid.uuid4().hex
            prefix = MANAGED_SNAPSHOT_PREFIX if managed else "snapshot-"
            snapshot_name = f"{prefix}{snapshot_id}"
            snapshot_path = self.index_dir / snapshot_name
            temporary_directory = Path(
                tempfile.mkdtemp(
                    prefix=MANAGED_TEMP_PREFIX if managed else ".snapshot-tmp-", dir=self.index_dir
                )
            )

            index_path = temporary_directory / "index.faiss"
            metadata_path = temporary_directory / "metadata.json"
            faiss.write_index(self._index, str(index_path))
            with index_path.open("r+b") as index_file:
                index_sha256 = hashlib.file_digest(index_file, "sha256").hexdigest()
                os.fsync(index_file.fileno())
            metadata = {
                "format_version": METADATA_FORMAT_VERSION,
                "dimension": EMBEDDING_DIMENSION,
                "embedding": self._embedding_metadata(),
                "index_sha256": index_sha256,
                "chunks": [self._chunk_to_dict(chunk) for chunk in self._chunks],
            }
            with metadata_path.open("w", encoding="utf-8") as metadata_file:
                json.dump(metadata, metadata_file, ensure_ascii=False)
                metadata_file.flush()
                os.fsync(metadata_file.fileno())

            sync_directory(temporary_directory)
            os.replace(temporary_directory, snapshot_path)
            temporary_directory = None
            sync_directory(self.index_dir)
            sync_directory(self.index_dir.parent)

            return snapshot_name
        except Exception as exc:
            raise VectorStoreError(
                f"Could not save vector index under {self.index_dir}: {exc}"
            ) from exc
        finally:
            if temporary_directory is not None:
                shutil.rmtree(temporary_directory, ignore_errors=True)

    def current_snapshot(self) -> str | None:
        pointer_path = self.index_dir / "current.json"
        if not pointer_path.exists():
            return None
        try:
            with pointer_path.open(encoding="utf-8") as pointer_file:
                pointer = json.load(pointer_file)
            snapshot_name = pointer.get("snapshot") if isinstance(pointer, dict) else None
            if (
                not isinstance(snapshot_name, str)
                or Path(snapshot_name).name != snapshot_name
                or not snapshot_name.startswith("snapshot-")
            ):
                raise ValueError("current.json contains an invalid snapshot name.")
            return snapshot_name
        except Exception as exc:
            raise VectorStoreError("Could not read the active vector snapshot.") from exc

    def activate_snapshot(self, snapshot_name: str | None) -> None:
        """Atomically activate a prepared snapshot, or restore a previous one."""
        pointer_path = self.index_dir / "current.json"
        temporary_pointer: Path | None = None
        try:
            self.index_dir.mkdir(parents=True, exist_ok=True)
            if snapshot_name is None:
                pointer_path.unlink(missing_ok=True)
                return
            if (
                Path(snapshot_name).name != snapshot_name
                or not snapshot_name.startswith("snapshot-")
                or not (self.index_dir / snapshot_name).is_dir()
            ):
                raise ValueError("The requested vector snapshot is unavailable.")

            temporary_pointer = self.index_dir / f".current-{uuid.uuid4().hex}.tmp"
            with temporary_pointer.open("w", encoding="utf-8") as pointer_file:
                json.dump({"snapshot": snapshot_name}, pointer_file)
                pointer_file.flush()
                os.fsync(pointer_file.fileno())
            os.replace(temporary_pointer, pointer_path)
            temporary_pointer = None
        except Exception as exc:
            raise VectorStoreError("Could not activate the vector snapshot.") from exc
        finally:
            if temporary_pointer is not None:
                temporary_pointer.unlink(missing_ok=True)

    def load(self) -> None:
        try:
            snapshot_name = self.current_snapshot()
            if snapshot_name is None:
                raise FileNotFoundError(self.index_dir / "current.json")
        except (OSError, VectorStoreError) as exc:
            raise VectorStoreError(
                f"Could not load a valid vector index from {self.index_dir}: {exc}"
            ) from exc
        self._load_snapshot(snapshot_name, follow_file_pointer=True)

    def open_snapshot(self, snapshot_name: str) -> "VectorStore":
        """Return an immutable loaded generation independent of future publication."""
        with self._state_lock:
            if self._open_generation is not None and self._open_generation[0] == snapshot_name:
                return self._open_generation[1]
            store = VectorStore(self.index_dir, self.embedding_service)
            store._load_snapshot(snapshot_name)
            self._open_generation = (snapshot_name, store)
            return store

    def _load_snapshot(self, snapshot_name: str, *, follow_file_pointer: bool = False) -> None:
        try:
            if Path(snapshot_name).name != snapshot_name or not snapshot_name.startswith("snapshot-"):
                raise ValueError("current.json contains an invalid snapshot name.")

            snapshot_path = self.index_dir / snapshot_name
            metadata_path = snapshot_path / "metadata.json"
            index_path = snapshot_path / "index.faiss"
            with metadata_path.open(encoding="utf-8") as metadata_file:
                metadata = json.load(metadata_file)

            chunks = self._metadata_to_chunks(metadata)
            with index_path.open("rb") as index_file:
                index_sha256 = hashlib.file_digest(index_file, "sha256").hexdigest()
            if metadata.get("index_sha256") != index_sha256:
                raise ValueError("The FAISS index checksum does not match its snapshot.")
            index = faiss.read_index(str(index_path))
            if index.d != EMBEDDING_DIMENSION:
                raise ValueError(
                    f"FAISS index dimension is {index.d}; expected {EMBEDDING_DIMENSION}."
                )
            if index.metric_type != faiss.METRIC_INNER_PRODUCT:
                raise ValueError("FAISS index must use the inner-product metric.")
            if index.ntotal != len(chunks):
                raise ValueError(
                    f"FAISS index contains {index.ntotal} vectors, but metadata contains "
                    f"{len(chunks)} chunks."
                )
        except Exception as exc:
            raise VectorStoreError(
                f"Could not load a valid vector index from {self.index_dir}: {exc}"
            ) from exc

        with self._state_lock:
            self._index = index
            self._chunks = chunks
            self._loaded_snapshot_name = snapshot_name
            self._loaded_from_disk = follow_file_pointer

    def search(
        self,
        query: str,
        top_k: int = 5,
        *,
        allowed_source_paths: set[str] | None = None,
    ) -> list[SearchResult]:
        if top_k <= 0:
            raise ValueError("top_k must be positive.")
        with self._state_lock:
            if self._index is None:
                raise VectorStoreError("Build or load an index before searching it.")
            if self._loaded_from_disk:
                active_snapshot = self.current_snapshot()
                if active_snapshot != self._loaded_snapshot_name and active_snapshot is not None:
                    self.load()
            index = self._index
            chunks = self._chunks
        if index is None:
            raise VectorStoreError("Build or load an index before searching it.")
        if index.ntotal == 0:
            return []

        params = None
        if allowed_source_paths is not None:
            allowed_ids = np.array(
                [
                    position
                    for position, chunk in enumerate(chunks)
                    if chunk.source_path in allowed_source_paths
                ],
                dtype=np.int64,
            )
            if not allowed_ids.size:
                return []
            selector = faiss.IDSelectorBatch(allowed_ids)
            params = faiss.SearchParameters(sel=selector)

        try:
            query_embedding = self.embedding_service.encode_query(query)
        except Exception as exc:
            raise VectorStoreError("Could not generate the query embedding.") from exc
        self._validate_embeddings(query_embedding, 1, "query")

        try:
            if params is None:
                scores, indexes = index.search(query_embedding, top_k)
            else:
                scores, indexes = index.search(query_embedding, top_k, params=params)
        except Exception as exc:
            raise VectorStoreError("FAISS search failed.") from exc

        results = []
        for score, chunk_index in zip(scores[0], indexes[0]):
            if chunk_index < 0 or chunk_index >= len(chunks):
                continue
            chunk = chunks[int(chunk_index)]
            if allowed_source_paths is not None and chunk.source_path not in allowed_source_paths:
                continue
            results.append(SearchResult(chunk=chunk, score=float(score)))
        return results

    @staticmethod
    def _validate_embeddings(embeddings: Any, expected_rows: int, label: str) -> None:
        if not isinstance(embeddings, np.ndarray):
            raise VectorStoreError(f"The {label} embeddings must be a NumPy array.")
        expected_shape = (expected_rows, EMBEDDING_DIMENSION)
        if embeddings.shape != expected_shape:
            raise VectorStoreError(
                f"The {label} embeddings have shape {embeddings.shape}; expected {expected_shape}."
            )
        if embeddings.dtype != np.float32:
            raise VectorStoreError(
                f"The {label} embeddings use dtype {embeddings.dtype}; expected float32."
            )
        if not np.isfinite(embeddings).all():
            raise VectorStoreError(f"The {label} embeddings contain non-finite values.")
        norms = np.linalg.norm(embeddings, axis=1)
        if not np.allclose(norms, 1.0, rtol=1e-3, atol=1e-3):
            raise VectorStoreError(
                f"The {label} embeddings must have approximately unit L2 norms."
            )

    @staticmethod
    def _chunk_to_dict(chunk: DocumentChunk) -> dict[str, Any]:
        return {
            "text": chunk.text,
            "source_path": chunk.source_path,
            "document_name": chunk.document_name,
            "page_number": chunk.page_number,
            "chunk_index": chunk.chunk_index,
        }

    def _embedding_metadata(self) -> dict[str, str | None]:
        return {
            "model": self.embedding_service.model_name,
            "revision": self.embedding_service.model_revision,
            "query_instruction": QUERY_INSTRUCTION,
            "normalization": "l2",
        }

    def _metadata_to_chunks(self, metadata: Any) -> list[DocumentChunk]:
        if not isinstance(metadata, dict):
            raise ValueError("Metadata must be a JSON object.")
        format_version = metadata.get("format_version")
        if type(format_version) is not int or format_version != METADATA_FORMAT_VERSION:
            raise ValueError("Unsupported vector metadata format version.")
        dimension = metadata.get("dimension")
        if type(dimension) is not int or dimension != EMBEDDING_DIMENSION:
            raise ValueError("Metadata embedding dimension is invalid.")
        if metadata.get("embedding") != self._embedding_metadata():
            raise ValueError("Snapshot embedding model or version is incompatible.")
        entries = metadata.get("chunks")
        if not isinstance(entries, list):
            raise ValueError("Metadata chunks must be a list.")

        chunks = []
        for position, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise ValueError(f"Metadata entry {position} must be an object.")
            text = entry.get("text")
            source_path = entry.get("source_path")
            document_name = entry.get("document_name")
            page_number = entry.get("page_number")
            chunk_index = entry.get("chunk_index")
            if not all(isinstance(value, str) for value in (text, source_path, document_name)):
                raise ValueError(f"Metadata entry {position} has invalid text or source fields.")
            if page_number is not None and (
                not isinstance(page_number, int) or isinstance(page_number, bool) or page_number < 1
            ):
                raise ValueError(f"Metadata entry {position} has an invalid page number.")
            if not isinstance(chunk_index, int) or isinstance(chunk_index, bool) or chunk_index < 0:
                raise ValueError(f"Metadata entry {position} has an invalid chunk index.")
            chunks.append(
                DocumentChunk(
                    text=text,
                    source_path=source_path,
                    document_name=document_name,
                    page_number=page_number,
                    chunk_index=chunk_index,
                )
            )
        return chunks
