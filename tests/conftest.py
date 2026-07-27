from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pytest

from marginalia.models import ContextItem
from marginalia.retrieval.embeddings import Embedder

FIXTURES_DIR = Path(__file__).parent / "fixtures"


class FakeEmbedder:
    """Deterministic, network-free stand-in for SentenceTransformerEmbedder."""

    model_name = "fake-hash-embedder"
    model_revision = "test"

    def encode(self, texts: list[str]) -> np.ndarray:
        dim = 8
        vectors = np.zeros((len(texts), dim), dtype=np.float32)
        for i, text in enumerate(texts):
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            for j in range(dim):
                vectors[i, j] = digest[j] / 255.0
        return vectors


@pytest.fixture
def fake_embedder() -> Embedder:
    return FakeEmbedder()


@pytest.fixture
def sample_corpus_path() -> Path:
    return FIXTURES_DIR / "sample_clippings.json"
