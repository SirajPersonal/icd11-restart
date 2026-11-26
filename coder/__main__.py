"""python -m coder IN OUT

Reads JSONL lines {"id", "text"} and writes one {"id", "codes"} line per
input id. A malformed line never stops the run: its id and as much of its
text as can be read are salvaged when possible (no text means an empty code
list), otherwise the line is skipped with a warning on stderr. The output is written to a temporary file and moved
into place, so a crash never leaves a half-written file.

The offline answers are written first. Then, when OPENAI_API_KEY or
ANTHROPIC_API_KEY is set and the API answers, an LLM picks codes from the
retrieved candidates, and the file is rewritten as answers arrive. Any
failure keeps that note's offline answer (see coder/llm.py, docs/LLM.md).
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
_TEXT = re.compile(r'"text"\s*:\s*"')
_STR = re.compile(r'(?:[^"\\]|\\.)*')
_ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}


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
                    except ValueError:  # a bad escape inside the id: keep it as written
                        nid = m.group(1)[1:-1]
                    text = _salvage_text(line.rstrip("\r\n"))
                    warn(f"line {no}: malformed JSON, salvaged id {nid!r}"
                         + (" and text" if text else ", writing no codes"))
                    notes.append((nid, text))
                    continue
                warn(f"line {no}: malformed and no id found, skipped")
    return notes


def _salvage_text(line: str) -> str | None:
    """Best-effort text of a malformed line: what follows "text": with JSON escapes undone."""
    m = _TEXT.search(line)
    if not m:
        return None
    raw = _STR.match(line, m.end()).group()  # up to the closing quote, or the end of a cut line

    def unescape(e: re.Match) -> str:
        s = e.group(1)
        return chr(int(s[1:], 16)) if s[0] == "u" else _ESC.get(s, s)

    text = re.sub(r"\\(u[0-9a-fA-F]{4}|.)", unescape, raw)
    # join surrogate pairs from \\uXXXX escapes; a lone surrogate becomes U+FFFD
    text = text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return text if text.strip() else None


def code_offline(coder, notes) -> list[dict]:
    """The offline step: one {"id", "codes"} per note."""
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


def _margin(cands: list[dict]) -> float:
    """Relative gap between the two best candidates; small = the offline answer is unsure."""
    if len(cands) < 2 or cands[0]["score"] <= 0:
        return 0.0
    return (cands[0]["score"] - cands[1]["score"]) / cands[0]["score"]


def _online_note(coder, llm, task: dict) -> tuple[list[str], int]:
    """(codes, calls) for one note; any Failure keeps what we have."""
    from . import prompt as P

    text, offline, lang = task["text"], task["offline"], task["lang"]
    ans = llm.ask(P.SYSTEM, task["user"])
    codes = P.finalize(coder, text, ans.get("codes"), set(task["shown"]), offline)
    search = ans.get("search") if isinstance(ans.get("search"), str) else ""
    if not (search.strip() or ans.get("confidence") == "low") or not llm.can_call():
        return codes, 1
    q = f"{ans.get('primary_english') or ''} {search}".strip()
    picked = [c for c in ans.get("codes") or [] if isinstance(c, str) and coder.is_valid(c)]
    more = [c["code"] for c in coder.candidates(q, 40)] if q else []
    merged = list(dict.fromkeys(picked + more + task["codes"]))
    tree, shown = P.candidate_tree(coder, merged, lang)
    try:
        ans2 = llm.ask(P.SYSTEM, P.user_message(text, tree, previous=ans))
    except Exception:  # the first answer stands
        return codes, 2
    return P.finalize(coder, text, ans2.get("codes"), set(shown), codes), 2


def code_online(coder, notes, rows: list[dict], dst: Path, t_start: float, env=os.environ) -> None:
    """Upgrade the offline rows with the LLM, rewriting dst as answers arrive.

    Does nothing without a key or when the API (or its proxy) is unreachable.
    Every failure leaves that note's offline answer in place.
    """
    from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

    from . import llm as L
    from . import prompt as P

    keys = {p: env.get(k, "").strip() for p, k in L.KEYS.items()}
    keys = {p: k for p, k in keys.items() if k}
    if not keys:
        return
    urls = {"openai": env.get("CODER_OPENAI_URL") or L.OPENAI_URL,
            "anthropic": env.get("CODER_ANTHROPIC_URL") or L.ANTHROPIC_URL}
    up = {p for p in keys if L.reachable(urls[p], env)}
    if not up:
        warn("API not reachable, offline answers only")
        return
    tasks = []
    for i, (nid, text) in enumerate(notes):
        if not text:
            continue
        try:
            cands = coder.candidates(text, 40)
            codes = [c["code"] for c in cands]
            lang = P.note_language(coder.nodes, text, codes)
            tree, shown = P.candidate_tree(coder, codes, lang)
            tasks.append({"i": i, "text": text, "offline": rows[i]["codes"], "codes": codes, "lang": lang,
                          "shown": shown, "user": P.user_message(text, tree), "margin": _margin(cands)})
        except Exception as e:
            warn(f"id {nid!r}: prompt: {type(e).__name__}: {e}")
    if not tasks:
        return
    cap = float(env.get("CODER_BUDGET_USD") or "0.90")
    user_tok = sum(L.approx_tokens(t["user"]) for t in tasks) / len(tasks)
    sys_tok = L.approx_tokens(P.SYSTEM)
    chain = L.choose(set(up), len(tasks), user_tok, sys_tok, cap, env.get("CODER_MODEL") or None)
    if not chain:
        return
    projected = L.project(chain[0], len(tasks), user_tok, sys_tok)
    warn(f"model {chain[0]} (fallbacks: {', '.join(chain[1:]) or 'none'}), {len(tasks)} notes, "
         f"~{user_tok:.0f}+{sys_tok:.0f} tokens per prompt, projected ${projected:.3f} of ${cap:.2f}")
    deadline = t_start + float(env.get("CODER_DEADLINE_S") or "3000")
    client = L.LLM(chain, keys, L.Ledger(cap), deadline, env=env)
    tasks.sort(key=lambda t: t["margin"])  # least sure first
    every_n = 10
    every_s = float(env.get("CODER_FLUSH_S") or 10)
    done = changed = failed = second = 0
    with ThreadPoolExecutor(max_workers=int(env.get("CODER_WORKERS") or 8)) as pool:
        futs = {}
        for t in tasks:
            futs[pool.submit(_skip_or_run, coder, client, t)] = t
        pending, last, since = set(futs), time.monotonic(), 0
        while pending:
            fin, pending = wait(pending, timeout=1.0, return_when=FIRST_COMPLETED)
            for f in fin:
                t = futs[f]
                done += 1
                since += 1
                try:
                    res = f.result()
                except Exception as e:
                    failed += 1
                    if not isinstance(e, L.Failure) or str(e) not in ("deadline", "circuit open", "no usable model"):
                        warn(f"note {notes[t['i']][0]!r}: {type(e).__name__}: {e}")
                    continue
                if res is None:
                    continue
                codes, calls = res
                second += calls == 2
                if codes and all(coder.is_valid(c) for c in codes):
                    changed += codes != rows[t["i"]]["codes"]
                    rows[t["i"]] = {"id": rows[t["i"]]["id"], "codes": codes}
            if since >= every_n or (since and time.monotonic() - last >= every_s):
                write_atomic(dst, rows)
                last, since = time.monotonic(), 0
    write_atomic(dst, rows)
    s = client.stats
    warn(f"online: {s['ok']} answers from {s['calls']} calls ({second} second rounds), "
         f"{changed} notes changed, {failed} kept offline after errors, "
         f"spent ${client.ledger.spent:.4f}, tokens in {s['in_tokens']} (cached {s['cached_tokens']}) "
         f"out {s['out_tokens']}, breaker {'open' if client.breaker.open else 'closed'}"
         + "".join(f", {k} {v}" for k, v in sorted(s.items()) if k.startswith(("http_", "transport", "malformed",
                                                                               "budget"))))


def _skip_or_run(coder, client, task):
    if not client.can_call():
        return None
    return _online_note(coder, client, task)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("usage: python -m coder IN.jsonl OUT.jsonl", file=sys.stderr)
        return 2
    src, dst = Path(args[0]), Path(args[1])
    from .coder import Coder

    t_start = time.monotonic()
    t0 = time.perf_counter()
    notes = read_notes(src)
    coder = Coder.load()
    t1 = time.perf_counter()
    rows = code_offline(coder, notes)
    t2 = time.perf_counter()
    write_atomic(dst, rows)
    per = (t2 - t1) / max(len(notes), 1) * 1000
    warn(f"{len(rows)} notes, index {t1 - t0:.1f} s, {per:.0f} ms/note")
    try:
        code_online(coder, notes, rows, dst, t_start)
    except Exception as e:  # the offline file is already in place
        warn(f"online step stopped: {type(e).__name__}: {e}")
        write_atomic(dst, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
