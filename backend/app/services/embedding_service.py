from typing import Any

import numpy as np

from backend.app.services.document_chunker import DocumentChunk

MODEL_NAME = "BAAI/bge-small-en-v1.5"
MODEL_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "
BATCH_SIZE = 8
EMBEDDING_DIMENSION = 384


class EmbeddingServiceError(RuntimeError):
    """Raised when the embedding model cannot load or encode input."""


class EmbeddingService:
    def __init__(self, model_name: str = MODEL_NAME, revision: str | None = None) -> None:
        self.model_name = model_name
        self.model_revision = revision or (MODEL_REVISION if model_name == MODEL_NAME else None)
        self._model: Any | None = None

    def _get_model(self) -> Any:
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                model = SentenceTransformer(
                    self.model_name, device="cpu", revision=self.model_revision
                )
            except Exception as exc:
                raise EmbeddingServiceError(
                    f"Could not load embedding model '{self.model_name}' on CPU: {exc}"
                ) from exc
            self._model = model

        return self._model

    def _encode(self, texts: list[str], description: str) -> np.ndarray:
        model = self._get_model()
        try:
            embeddings = model.encode(
                texts,
                batch_size=BATCH_SIZE,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            embeddings = np.asarray(embeddings, dtype=np.float32)
        except Exception as exc:
            raise EmbeddingServiceError(
                f"Could not encode {description}: {exc}"
            ) from exc

        expected_shape = (len(texts), EMBEDDING_DIMENSION)
        if embeddings.shape != expected_shape:
            raise EmbeddingServiceError(
                f"Embedding model returned shape {embeddings.shape}; "
                f"expected {expected_shape}."
            )

        return embeddings

    def encode_chunks(self, chunks: list[DocumentChunk]) -> np.ndarray:
        if not chunks:
            return np.empty((0, EMBEDDING_DIMENSION), dtype=np.float32)

        texts = [chunk.text for chunk in chunks]
        return self._encode(texts, "document chunks")

    def encode_query(self, query: str) -> np.ndarray:
        normalized_query = query.strip()
        if not normalized_query:
            raise ValueError("query must not be empty or whitespace-only.")

        query_text = QUERY_INSTRUCTION + normalized_query
        return self._encode([query_text], "the query")
