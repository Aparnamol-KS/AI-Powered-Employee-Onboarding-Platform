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
)

METADATA_FORMAT_VERSION = 1
DEFAULT_INDEX_DIRECTORY = Path(__file__).resolve().parents[3] / "data" / "vector_store"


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

    def prepare_snapshot(self) -> str:
        """Write a complete immutable snapshot without changing the active index."""
        if self._index is None:
            raise VectorStoreError("Build or load an index before saving it.")

        temporary_directory: Path | None = None
        try:
            self.index_dir.mkdir(parents=True, exist_ok=True)
            snapshot_id = uuid.uuid4().hex
            snapshot_name = f"snapshot-{snapshot_id}"
            snapshot_path = self.index_dir / snapshot_name
            temporary_directory = Path(
                tempfile.mkdtemp(prefix=".snapshot-tmp-", dir=self.index_dir)
            )

            index_path = temporary_directory / "index.faiss"
            metadata_path = temporary_directory / "metadata.json"
            faiss.write_index(self._index, str(index_path))
            metadata = {
                "format_version": METADATA_FORMAT_VERSION,
                "dimension": EMBEDDING_DIMENSION,
                "chunks": [self._chunk_to_dict(chunk) for chunk in self._chunks],
            }
            with metadata_path.open("w", encoding="utf-8") as metadata_file:
                json.dump(metadata, metadata_file, ensure_ascii=False)
                metadata_file.flush()
                os.fsync(metadata_file.fileno())

            os.replace(temporary_directory, snapshot_path)
            temporary_directory = None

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
        pointer_path = self.index_dir / "current.json"
        try:
            with pointer_path.open(encoding="utf-8") as pointer_file:
                pointer = json.load(pointer_file)
            if not isinstance(pointer, dict) or not isinstance(pointer.get("snapshot"), str):
                raise ValueError("current.json must contain a snapshot name.")
            snapshot_name = pointer["snapshot"]
            if Path(snapshot_name).name != snapshot_name or not snapshot_name.startswith("snapshot-"):
                raise ValueError("current.json contains an invalid snapshot name.")

            snapshot_path = self.index_dir / snapshot_name
            metadata_path = snapshot_path / "metadata.json"
            index_path = snapshot_path / "index.faiss"
            with metadata_path.open(encoding="utf-8") as metadata_file:
                metadata = json.load(metadata_file)

            chunks = self._metadata_to_chunks(metadata)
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
            self._loaded_from_disk = True

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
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

        try:
            query_embedding = self.embedding_service.encode_query(query)
        except Exception as exc:
            raise VectorStoreError("Could not generate the query embedding.") from exc
        self._validate_embeddings(query_embedding, 1, "query")

        try:
            scores, indexes = index.search(query_embedding, top_k)
        except Exception as exc:
            raise VectorStoreError("FAISS search failed.") from exc

        results = []
        for score, chunk_index in zip(scores[0], indexes[0]):
            if chunk_index < 0 or chunk_index >= len(chunks):
                continue
            results.append(
                SearchResult(chunk=chunks[int(chunk_index)], score=float(score))
            )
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

    @staticmethod
    def _metadata_to_chunks(metadata: Any) -> list[DocumentChunk]:
        if not isinstance(metadata, dict):
            raise ValueError("Metadata must be a JSON object.")
        format_version = metadata.get("format_version")
        if type(format_version) is not int or format_version != METADATA_FORMAT_VERSION:
            raise ValueError("Unsupported vector metadata format version.")
        dimension = metadata.get("dimension")
        if type(dimension) is not int or dimension != EMBEDDING_DIMENSION:
            raise ValueError("Metadata embedding dimension is invalid.")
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
