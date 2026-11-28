"""Optional multilingual sentence encoder (multilingual-e5-small, ONNX).

The only part of the coder that needs third-party packages (numpy,
onnxruntime, tokenizers) and files outside the repo: the model, its
tokenizer and the code vectors, built into the image by
scripts/build_vectors.py under enc/ (or $CODER_ENC_DIR). If anything is
missing or fails to load, load() warns once on stderr and returns None, and
the coder runs on BM25 and char n-grams alone, exactly as without it.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .data import ROOT

MAX_TOKENS = 512
MODEL = "model.onnx"
TOKENIZER = "tokenizer.json"
VECTORS = "vectors.npz"


def enc_dir() -> Path:
    return Path(os.environ.get("CODER_ENC_DIR") or ROOT / "enc")


class Encoder:
    """Mean-pooled, unit-length e5 embeddings, plus code vectors if built."""

    def __init__(self, d: Path, codes: list[str] | None = None, threads: int = 0):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.np = np
        tok = Tokenizer.from_file(str(d / TOKENIZER))
        tok.enable_truncation(MAX_TOKENS)
        tok.enable_padding()
        self.tok = tok
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = threads
        self.sess = ort.InferenceSession(str(d / MODEL), opt, providers=["CPUExecutionProvider"])
        self.vecs = None
        if codes is not None:
            z = np.load(d / VECTORS)
            row = {c: i for i, c in enumerate(z["codes"].tolist())}
            missing = [c for c in codes if c not in row]
            if missing:
                raise ValueError(f"{len(missing)} codes have no vector, e.g. {missing[0]}")
            self.vecs = z["vecs"][[row[c] for c in codes]].astype(np.float32)

    def embed(self, texts: list[str]):
        """(len(texts), 384) float32, unit rows. Texts carry their e5 prefix."""
        np = self.np
        enc = self.tok.encode_batch(texts)
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        h = self.sess.run(None, {"input_ids": ids, "attention_mask": mask,
                                 "token_type_ids": np.zeros_like(ids)})[0]
        m = mask[..., None].astype(np.float32)
        v = (h * m).sum(1) / np.maximum(m.sum(1), 1e-9)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def top(self, text: str, n: int) -> list[tuple[int, float]]:
        """(code index, cosine) of the n codes nearest to a query, best first."""
        np = self.np
        cos = self.vecs @ self.embed(["query: " + text])[0]
        idx = np.argpartition(-cos, n)[:n]
        idx = idx[np.argsort(-cos[idx])]
        return [(int(i), float(cos[i])) for i in idx]


def load(codes: list[str]) -> Encoder | None:
    """The encoder with vectors aligned to codes, or None (one warning)."""
    if os.environ.get("CODER_NO_ENCODER"):
        return None
    try:
        return Encoder(enc_dir(), codes)
    except Exception as e:  # missing package, file or vectors: stdlib path
        print(f"coder: encoder off ({enc_dir()}: {type(e).__name__}: {e}); BM25 and n-grams only",
              file=sys.stderr)
        return None
