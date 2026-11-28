"""Score the offline coder on dev (and on the held-out set, aggregate only).

python scripts/evaluate.py [--per-note out/dev_per_note.jsonl] [--dev-only]

Prints score.py's lines, timing and candidate recall@k on dev. A dev note
counts for recall@k when a gold code, or a category whose specificity walk
reaches a gold code, is among candidates(text, k).

If eval/heldout_notes.jsonl exists it is coded and scored too, but only
score.py's aggregate lines are printed; nothing about its notes is shown.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from coder import Coder  # noqa: E402
from coder.__main__ import code_offline, read_notes, write_atomic  # noqa: E402

DEV = ROOT / "data" / "dev_notes.jsonl"
HELDOUT = ROOT / "eval" / "heldout_notes.jsonl"
MMS = ROOT / "data" / "mms-2026-01.json"
OUT = ROOT / "out"
KS = (10, 20, 40, 60)


def score(gold: Path, pred: Path, per_note: str | None = None) -> str:
    cmd = [sys.executable, str(ROOT / "score.py"), "--gold", str(gold), "--pred", str(pred), "--mms", str(MMS)]
    if per_note:
        cmd += ["--per-note", per_note]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    return (r.stdout + r.stderr).strip()


def recall(coder: Coder, path: Path, family: bool = False) -> dict[int, int]:
    """Notes with a hit in the top k. family: a code sharing the gold's stem counts."""
    hits = {k: 0 for k in KS}
    for line in open(path, encoding="utf-8"):
        row = json.loads(line)
        gold = {g.split("&")[0].split("/")[0].upper() for g in row["gold"]}
        stems = {g.split(".")[0] for g in gold}
        q, _, clean = coder._query(row["text"])
        cands = [c["code"] for c in coder.candidates(row["text"], max(KS))]
        first = None
        for i, c in enumerate(cands):
            if c in gold or coder.resolve(c, q, clean) in gold or (family and c.split(".")[0] in stems):
                first = i
                break
        for k in KS:
            hits[k] += first is not None and first < k
    return hits


def run(coder: Coder, src: Path, dst: Path) -> tuple[int, float]:
    notes = read_notes(src)
    t = time.perf_counter()
    write_atomic(dst, code_offline(coder, notes))
    return len(notes), time.perf_counter() - t


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-note", help="write score.py per-note results for dev here")
    ap.add_argument("--dev-only", action="store_true", help="skip the held-out set (use while tuning)")
    ap.add_argument("--recall", action="store_true",
                    help="also print held-out candidate recall@k (aggregate; gold stem counts)")
    args = ap.parse_args()

    t = time.perf_counter()
    coder = Coder.load()
    build = time.perf_counter() - t
    print(f"index build {build:.1f} s")

    n, secs = run(coder, DEV, OUT / "dev_predictions.jsonl")
    print(f"dev: {n} notes in {secs:.1f} s ({secs / n * 1000:.0f} ms/note)")
    print(score(DEV, OUT / "dev_predictions.jsonl", args.per_note))
    hits = recall(coder, DEV)
    print("dev candidate recall: " + "  ".join(f"@{k} {hits[k]}/{n}" for k in KS))

    if HELDOUT.exists() and not args.dev_only:
        n, secs = run(coder, HELDOUT, OUT / "heldout_predictions.jsonl")
        print(f"held-out: {n} notes in {secs:.1f} s ({secs / n * 1000:.0f} ms/note)")
        print(score(HELDOUT, OUT / "heldout_predictions.jsonl"))
        if args.recall:
            hits = recall(coder, HELDOUT, family=True)
            print("held-out family recall: " + "  ".join(f"@{k} {hits[k]}/{n}" for k in KS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
