"""Dense embeddings for ContextItems: a pinned sentence-transformer by default,
with an injectable Embedder so tests never need network access or model weights
(docs/PLAN.md §5.3, §5.4).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

import numpy as np

from marginalia.models import ContextItem

DEFAULT_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_MODEL_REVISION = "8b3219a92973c328a8e22fadcfa821b5dc75636a"


class Embedder(Protocol):
    model_name: str
    model_revision: str

    def encode(self, texts: list[str]) -> np.ndarray: ...


class SentenceTransformerEmbedder:
    """Lazily imports sentence-transformers so importing this module never
    requires the dependency unless a real embedder is actually constructed."""

    def __init__(
        self, model_name: str = DEFAULT_MODEL_NAME, model_revision: str = DEFAULT_MODEL_REVISION
    ) -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.model_revision = model_revision
        self._model = SentenceTransformer(model_name, revision=model_revision)

    def encode(self, texts: list[str]) -> np.ndarray:
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return np.asarray(vectors, dtype=np.float32)


def build_embeddings(
    items: list[ContextItem], embedder: Embedder
) -> tuple[np.ndarray, list[str]]:
    """Returns (matrix, item_ids) where matrix[i] corresponds to item_ids[i]."""
    texts = [item.text for item in items]
    item_ids = [item.id for item in items]
    matrix = embedder.encode(texts) if texts else np.zeros((0, 0), dtype=np.float32)
    return matrix, item_ids


def save_embeddings(matrix: np.ndarray, item_ids: list[str], output_dir: Path) -> None:
    output_dir = Path(output_dir)
    np.save(output_dir / "embeddings.npy", matrix)
    (output_dir / "item_ids.json").write_text(json.dumps(item_ids))


def load_embeddings(artifact_dir: Path) -> tuple[np.ndarray, list[str]]:
    artifact_dir = Path(artifact_dir)
    matrix = np.load(artifact_dir / "embeddings.npy")
    item_ids = json.loads((artifact_dir / "item_ids.json").read_text())
    return matrix, item_ids
