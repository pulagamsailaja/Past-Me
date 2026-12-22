"""OnnxEmbedder plumbing, checked against a tiny ONNX model built in the test.

The tiny model has MiniLM's inputs and output (input_ids, attention_mask,
token_type_ids -> last_hidden_state) but just looks up a fixed vector per
token, so the expected embeddings can be computed by hand. The real model is
checked separately in test_embedding_parity.py.
"""

import numpy as np
import pytest

onnx = pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")
from onnx import TensorProto, helper, numpy_helper  # noqa: E402
from tokenizers import Tokenizer, models, pre_tokenizers  # noqa: E402

from app.embeddings import MAX_TOKENS, OnnxEmbedder  # noqa: E402

VOCAB = {"[PAD]": 0, "[UNK]": 1, "hello": 2, "world": 3, "past": 4, "me": 5}
# One 4-dim vector per token id; [PAD] is huge on purpose, so any padding leak shows.
TABLE = np.array(
    [
        [100.0, 100.0, 100.0, 100.0],  # [PAD]
        [0.0, 0.0, 0.0, 1.0],          # [UNK]
        [1.0, 0.0, 0.0, 0.0],          # hello
        [0.0, 1.0, 0.0, 0.0],          # world
        [0.0, 0.0, 1.0, 0.0],          # past
        [1.0, 1.0, 1.0, 1.0],          # me
    ],
    dtype=np.float32,
)


@pytest.fixture(scope="module")
def tiny_embedder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("tiny-model")

    tokenizer = Tokenizer(models.WordLevel(vocab=VOCAB, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
    tokenizer.save(str(folder / "tokenizer.json"))

    graph = helper.make_graph(
        nodes=[helper.make_node("Gather", ["table", "input_ids"], ["last_hidden_state"], axis=0)],
        name="tiny",
        inputs=[
            helper.make_tensor_value_info(name, TensorProto.INT64, ["batch", "tokens"])
            for name in ("input_ids", "attention_mask", "token_type_ids")
        ],
        outputs=[helper.make_tensor_value_info("last_hidden_state", TensorProto.FLOAT, ["batch", "tokens", 4])],
        initializer=[numpy_helper.from_array(TABLE, "table")],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 8
    onnx.save(model, str(folder / "model.onnx"))

    return OnnxEmbedder(folder / "model.onnx", folder / "tokenizer.json")


def expected(*tokens):
    vector = TABLE[[VOCAB[t] for t in tokens]].mean(axis=0)
    return vector / np.linalg.norm(vector)


def test_mean_pools_and_normalizes(tiny_embedder):
    result = tiny_embedder.embed_batch(["hello world"])

    assert result.shape == (1, 4)
    np.testing.assert_allclose(result[0], expected("hello", "world"), atol=1e-6)
    assert np.isclose(np.linalg.norm(result[0]), 1.0)


def test_padding_never_changes_a_vector(tiny_embedder):
    alone = tiny_embedder.embed_batch(["hello"])[0]
    in_batch = tiny_embedder.embed_batch(["hello", "hello world past me"])[0]  # "hello" gets 3 [PAD]s

    np.testing.assert_allclose(in_batch, alone, atol=1e-6)


def test_keeps_input_order(tiny_embedder):
    result = tiny_embedder.embed_batch(["past", "world", "hello"])

    for row, token in zip(result, ["past", "world", "hello"]):
        np.testing.assert_allclose(row, expected(token), atol=1e-6)


def test_long_text_is_truncated_to_the_model_limit(tiny_embedder):
    long_text = " ".join(["hello"] * MAX_TOKENS + ["world"] * 50)  # "world" falls past the limit

    np.testing.assert_allclose(tiny_embedder.embed_batch([long_text])[0], expected("hello"), atol=1e-6)


def test_empty_batch(tiny_embedder):
    assert tiny_embedder.embed_batch([]).shape[0] == 0
