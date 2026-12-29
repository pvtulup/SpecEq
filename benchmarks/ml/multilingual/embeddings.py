"""Optional local CPU encoder for the multilingual benchmark."""

import csv
import re
from pathlib import Path
from time import perf_counter

import numpy as np


def corpus():
    with Path(__file__).with_name("pairs.csv").open(encoding="utf8", newline="") as stream:
        return sorted(csv.DictReader(stream), key=lambda r: r["split"])


class Encoder:
    def __init__(self, root):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=128)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 6
        self.model = ort.InferenceSession(
            str(root / "model_quint8_avx2.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts):
        output = []
        for i in range(0, len(texts), 64):
            batch = self.tokenizer.encode_batch(texts[i : i + 64])
            ids = np.array([t.ids for t in batch], dtype=np.int64)
            mask = np.array([t.attention_mask for t in batch], dtype=np.int64)
            hidden = self.model.run(
                None,
                {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)},
            )[0]
            # L2 normalization cancels the mean-pooling divisor.
            pooled = (hidden * mask.astype(np.float32)[:, :, None]).sum(axis=1)
            output.append(pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12))
        return np.concatenate(output)


def cosine(q, t):
    return np.einsum("ij,ikj->ik", q, t.reshape(len(q), -1, q.shape[1])).ravel()


def encode_corpus(root):
    rows = corpus()
    start = perf_counter()
    encoder = Encoder(root)
    print("model load", perf_counter() - start, flush=True)
    for k in ("query", "title"):
        texts = [r[k] for r in rows[:: 10 if k == "query" else 1]]
        start = perf_counter()
        vectors = encoder.encode(texts)
        print(k, len(vectors), perf_counter() - start, flush=True)
        np.save(root / (k + ".npy"), vectors)


def words(text):
    return re.findall(r"[^\W\d_]+", text.casefold())


def word_index(rows, encoder, index=None):
    if index is None:
        index = {}
    vocab = sorted(
        {w for row in rows for key in ("query", "title") for w in words(row[key]) if w not in index}
    )
    if vocab:
        index.update(zip(vocab, encoder.encode(vocab), strict=True))
    return index


def alignment(rows, index):
    def matrix(text):
        return np.asarray([index[w] for w in words(text)])

    result = []
    previous = None
    for row in rows:
        if row["query"] != previous:
            previous = row["query"]
            q = matrix(previous)
        t = matrix(row["title"])
        if not q.size or not t.size:
            result.append((0.0, 0.0, 0.0, 0.0))
            continue
        scores = q @ t.T
        a, b = scores.max(axis=1), scores.max(axis=0)
        result.append((float(a.min()), float(a.mean()), float(b.min()), float(b.mean())))
    return result


if __name__ == "__main__":
    import sys

    encode_corpus(Path(sys.argv[1]))
