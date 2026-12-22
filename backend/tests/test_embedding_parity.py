"""The ONNX model must embed like SentenceTransformers (cosine similarity > 0.99).

Needs the real model files (scripts/fetch_model.py) and sentence-transformers
(dev only). CI sets REQUIRE_EMBEDDING_PARITY=1, so there this test fails
instead of skipping if anything is missing.
"""

import os
from pathlib import Path

import numpy as np
import pytest

from app.config import DEFAULT_EMBEDDING_MODEL_DIR
from app.embeddings import OnnxEmbedder

MODEL_DIR = Path(os.getenv("EMBEDDING_MODEL_DIR", DEFAULT_EMBEDDING_MODEL_DIR))
REQUIRED = os.getenv("REQUIRE_EMBEDDING_PARITY") == "1"
MIN_COSINE = 0.99

SENTENCES = [
    "I woke up, had my coffee and worked on Past Me.",
    "These days are hard for me, and I hope I get a job soon.",
    "Called Amma tonight and we laughed about old photos.",
    "Docker finally built and the healthcheck went green.",
    "Rain all day. Stayed in, read, made rasam.",
    "ok",
    "I worked incredibly hard to get the opportunity to study in the United States. " * 40,  # > 256 tokens
]


def _missing(reason):
    if REQUIRED:
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.fixture(scope="module")
def reference():
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        _missing("sentence-transformers is not installed")
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    return model.encode(SENTENCES, normalize_embeddings=True)


# The 8-bit model (onnx/model_quint8_avx2.onnx) was tried on 2026-12-22: min cosine 0.962
# on short text ("ok"), below 0.99, so the server uses fp32, which matched exactly (1.00000).
@pytest.mark.parametrize("onnx_file", ["onnx/model.onnx"])
def test_onnx_matches_sentence_transformers(reference, onnx_file):
    model_path = MODEL_DIR / onnx_file
    if not model_path.exists():
        _missing(f"{model_path} not found: run scripts/fetch_model.py")

    ours = OnnxEmbedder(model_path, MODEL_DIR / "tokenizer.json").embed_batch(SENTENCES)

    assert ours.shape == reference.shape == (len(SENTENCES), 384)
    cosine = (ours * reference).sum(axis=1)
    print(f"\n{onnx_file}: min cosine {cosine.min():.5f}, mean {cosine.mean():.5f}")
    assert cosine.min() > MIN_COSINE, f"lowest similarity {cosine.min():.4f} for {onnx_file}"
