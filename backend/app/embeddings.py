"""The MiniLM embedding model, loaded once per process.

The Docker image downloads the model at build time, so loading it here
reads from disk instead of the network. The import of
sentence_transformers is inside the function so tests and /health do not
need torch.
"""

from functools import lru_cache
from typing import Any

from app.config import get_settings

_loaded = False


@lru_cache
def get_model() -> Any:
    global _loaded
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(get_settings().embedding_model)
    _loaded = True
    return model


def is_model_loaded() -> bool:
    return _loaded


def embed(text: str) -> list[float]:
    """384 floats for all-MiniLM-L6-v2, normalized like the browser's embeddings."""
    vector = get_model().encode(text, normalize_embeddings=True)
    return vector.tolist()
