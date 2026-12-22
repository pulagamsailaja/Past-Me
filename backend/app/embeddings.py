"""all-MiniLM-L6-v2 sentence embeddings with ONNX Runtime: no PyTorch.

The ONNX export of the model and its tokenizer are downloaded at Docker
build time (scripts/fetch_model.py), so loading reads from disk. The
pipeline is the same as SentenceTransformers': tokenize (max 256 tokens),
run the transformer, mean-pool the token vectors over the real (unpadded)
tokens, then L2-normalize. The browser (transformers.js) does the same, so
vectors from all three agree.
"""

from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.config import get_settings

MAX_TOKENS = 256  # SentenceTransformers' max_seq_length for all-MiniLM-L6-v2

_loaded = False


class OnnxEmbedder:
    def __init__(self, model_path: Path, tokenizer_path: Path, threads: int = 1):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(tokenizer_path))
        tokenizer.enable_truncation(max_length=MAX_TOKENS)
        tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self._tokenizer = tokenizer

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads  # Render's free plan has 0.1 CPU
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False  # lower peak memory on a 512 MB host
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._session = ort.InferenceSession(
            str(model_path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._inputs = {i.name for i in self._session.get_inputs()}
        outputs = [o.name for o in self._session.get_outputs()]
        self._output = "last_hidden_state" if "last_hidden_state" in outputs else outputs[0]

    def embed_batch(self, texts: Sequence[str]) -> np.ndarray:
        """One normalized vector per text, in order. Shape: (len(texts), dim)."""
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        encodings = self._tokenizer.encode_batch(list(texts))
        input_ids = np.array([e.ids for e in encodings], dtype=np.int64)
        attention_mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
        feeds = {"input_ids": input_ids, "attention_mask": attention_mask}
        if "token_type_ids" in self._inputs:
            feeds["token_type_ids"] = np.zeros_like(input_ids)

        hidden = self._session.run([self._output], feeds)[0]  # (batch, tokens, dim)

        # Mean over real tokens only: padding must not change a sentence's vector.
        weights = attention_mask[..., None].astype(np.float32)
        pooled = (hidden * weights).sum(axis=1) / np.clip(weights.sum(axis=1), 1e-9, None)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return (pooled / norms).astype(np.float32)


@lru_cache
def get_model() -> OnnxEmbedder:
    global _loaded
    settings = get_settings()
    model_dir = Path(settings.embedding_model_dir)
    embedder = OnnxEmbedder(model_dir / settings.embedding_onnx_file, model_dir / "tokenizer.json")
    _loaded = True
    return embedder


def is_model_loaded() -> bool:
    return _loaded


def embed(text: str) -> list[float]:
    return get_model().embed_batch([text])[0].tolist()


def embed_many(texts: Sequence[str]) -> list[list[float]]:
    return get_model().embed_batch(texts).tolist()
