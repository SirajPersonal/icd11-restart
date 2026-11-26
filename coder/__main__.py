"""python -m coder IN OUT

Reads JSONL lines {"id", "text"} and writes one {"id", "codes"} line per
input id. A malformed line never stops the run: its id is salvaged when
possible (and gets an empty code list), otherwise the line is skipped with
a warning on stderr. The output is written to a temporary file and moved
into place, so a crash never leaves a half-written file.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

_ID = re.compile(r'"id"\s*:\s*("(?:[^"\\]|\\.)*"|-?\d+)')


def warn(msg: str) -> None:
    print(f"coder: {msg}", file=sys.stderr)


def read_notes(path: Path) -> list[tuple[object, str | None]]:
    """(id, text) per usable input line; text is None when only the id survived."""
    notes = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict) or "id" not in row:
                    raise ValueError("no id")
                text = row.get("text")
                notes.append((row["id"], text if isinstance(text, str) else None))
                if not isinstance(text, str):
                    warn(f"line {no}: id {row['id']!r} has no text, writing no codes")
            except (ValueError, TypeError):
                m = _ID.search(line)
                if m:
                    try:
                        nid = json.loads(m.group(1))
                    except ValueError:
                        nid = None
                    if nid is not None:
                        warn(f"line {no}: malformed JSON, salvaged id {nid!r}")
                        notes.append((nid, None))
                        continue
                warn(f"line {no}: malformed and no id found, skipped")
    return notes


def code_offline(coder, notes) -> list[dict]:
    """The offline step: one {"id", "codes"} per note. Phase 4 wraps this."""
    out = []
    for nid, text in notes:
        codes: list[str] = []
        if text:
            try:
                codes = coder.predict(text)
            except Exception as e:  # one bad note must not lose the others
                warn(f"id {nid!r}: {type(e).__name__}: {e}")
        out.append({"id": nid, "codes": codes})
    return out


def write_atomic(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".jsonl")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("usage: python -m coder IN.jsonl OUT.jsonl", file=sys.stderr)
        return 2
    src, dst = Path(args[0]), Path(args[1])
    from .coder import Coder

    t0 = time.perf_counter()
    notes = read_notes(src)
    coder = Coder.load()
    t1 = time.perf_counter()
    rows = code_offline(coder, notes)
    t2 = time.perf_counter()
    write_atomic(dst, rows)
    per = (t2 - t1) / max(len(notes), 1) * 1000
    warn(f"{len(rows)} notes, index {t1 - t0:.1f} s, {per:.0f} ms/note")
    return 0


if __name__ == "__main__":
    sys.exit(main())
