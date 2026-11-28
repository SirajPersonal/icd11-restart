"""Encode the English titles of the 18,375 scoring codes into enc/vectors.npz.

python scripts/build_vectors.py [ENC_DIR] [--fetch fp32|int8] [--parent]

--fetch first downloads model.onnx and tokenizer.json of
intfloat/multilingual-e5-small (MIT) at a pinned revision into ENC_DIR and
checks their SHA-256. ENC_DIR defaults to enc/ (or $CODER_ENC_DIR). Each
code is encoded as "passage: <title>"; --parent appends "; <parent title>"
(nearest enclosing category, else the block), which measured worse across
languages (DECISIONS #19). Vectors are unit-length float16.
Runs in the Docker build (see Dockerfile).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import ssl
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from coder.data import load_tree, load_valid_codes  # noqa: E402
from coder.encoder import VECTORS, Encoder, enc_dir  # noqa: E402

BATCH = 64
REPO = "https://huggingface.co/intfloat/multilingual-e5-small/resolve/"
REV = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
FILES = {  # variant -> [(remote path, local name, sha256)]
    "fp32": [("onnx/model.onnx", "model.onnx",
              "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665")],
    "int8": [("onnx/model_qint8_avx512_vnni.onnx", "model.onnx",
              "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88")],
}
TOKENIZER_FILE = ("onnx/tokenizer.json", "tokenizer.json",
                  "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39")


def fetch(d: Path, variant: str) -> None:
    d.mkdir(parents=True, exist_ok=True)
    ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or None)
    for remote, name, sha in FILES[variant] + [TOKENIZER_FILE]:
        h = hashlib.sha256()
        with urllib.request.urlopen(REPO + REV + "/" + remote, context=ctx, timeout=60) as r, \
                open(d / name, "wb") as f:
            while chunk := r.read(1 << 20):
                h.update(chunk)
                f.write(chunk)
        if h.hexdigest() != sha:
            (d / name).unlink()
            raise SystemExit(f"{remote}: sha256 mismatch")
        print(f"fetched {remote} -> {d / name}")


def passages(parent: bool) -> tuple[list[str], list[str]]:
    nodes, valid = load_tree(), load_valid_codes()
    codes, texts = [], []
    for n in nodes.values():
        if n.kind != "category" or n.code not in valid:
            continue
        t = n.title
        p = nodes.get(n.parent) if n.parent else None
        if parent and p is not None and p.kind in ("category", "block"):
            t = f"{t}; {p.title}"
        codes.append(n.code)
        texts.append("passage: " + t)
    return codes, texts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", nargs="?", type=Path, default=None)
    ap.add_argument("--parent", action="store_true", help="append the parent title")
    ap.add_argument("--fetch", choices=sorted(FILES), help="download the model first")
    args = ap.parse_args()
    d = args.dir or enc_dir()
    if args.fetch:
        fetch(d, args.fetch)
    codes, texts = passages(args.parent)
    enc = Encoder(d)
    t = time.perf_counter()
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # less padding
    vecs = np.zeros((len(texts), 384), dtype=np.float16)
    for s in range(0, len(order), BATCH):
        ix = order[s:s + BATCH]
        vecs[ix] = enc.embed([texts[i] for i in ix]).astype(np.float16)
    np.savez(d / VECTORS, codes=np.array(codes), vecs=vecs)
    print(f"{len(codes)} vectors in {time.perf_counter() - t:.0f} s -> {d / VECTORS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
