"""Grid over encoder variants and blend weights, on dev only.

python scripts/tune_encoder.py ENC_DIR [ENC_DIR ...]

Each ENC_DIR holds model.onnx, tokenizer.json and vectors.npz. Prints, per
configuration, the dev score.py lines and candidate recall@k, and per
variant a cross-lingual check that needs no notes: for 300 random codes, how
often the code's own French, Spanish, Russian, Chinese, Arabic or German
title (as the query) finds its English vector in the top 10.
The held-out set is never read here.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import coder.coder as cc  # noqa: E402
from coder.encoder import Encoder  # noqa: E402
from evaluate import DEV, KS, OUT, recall, run, score  # noqa: E402

GRID_N = (100, 200, 400)
GRID_W = (0.5, 1.0, 2.0, 3.0, 5.0)


def cached(enc: Encoder) -> Encoder:
    memo: dict[str, list] = {}
    top = enc.top

    def fast(text: str, n: int):
        if text not in memo:
            memo[text] = top(text, max(GRID_N))
        return memo[text][:n]

    enc.top = fast
    return enc


def crosslingual(coder: cc.Coder, enc: Encoder) -> str:
    rnd = random.Random(0)
    codes = rnd.sample(coder.index.codes, 300)
    pos = {c: i for i, c in enumerate(coder.index.codes)}
    out = []
    for lang in ("fr", "es", "ru", "zh", "ar", "de"):
        hit = tot = 0
        for c in codes:
            t = coder.nodes[c].titles.get(lang)
            if not t:
                continue
            tot += 1
            hit += pos[c] in {i for i, _ in enc.top(t, 10)}
        out.append(f"{lang} {hit}/{tot}")
    return "cross-lingual title->code @10: " + "  ".join(out)


def line(tag: str, coder: cc.Coder) -> None:
    n, _ = run(coder, DEV, OUT / "tune_dev.jsonl")
    s = score(DEV, OUT / "tune_dev.jsonl").replace("\n", " | ")
    h = recall(coder, DEV)
    print(f"{tag}: {s} | recall " + " ".join(f"@{k} {h[k]}" for k in KS), flush=True)


def main() -> int:
    coder = cc.Coder.load()
    keep = coder.enc
    coder.enc = None
    line("baseline", coder)
    for d in map(Path, sys.argv[1:]):
        enc = Encoder(d, coder.index.codes)
        print(f"== {d.name}: {crosslingual(coder, enc)}", flush=True)
        coder.enc = cached(enc)
        for n in GRID_N:
            cc.EMB_N = n
            for w in GRID_W:
                cc.EMB_W = w
                line(f"{d.name} N={n} W={w}", coder)
    coder.enc = keep
    return 0


if __name__ == "__main__":
    sys.exit(main())
