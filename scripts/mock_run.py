"""Dry run of the online path over the dev notes, against the local mock API.

python scripts/mock_run.py [--model gpt-6-luna] [--provider openai|anthropic]

Runs the real CLI in a subprocess with a fake key and CODER_*_URL pointing at
tests/mock_api.py, which answers every note with the offline top code. So
the score must equal the offline score, and the run shows the prompt sizes,
the call count and the projected cost of 300 notes. No real API is touched.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from coder import Coder  # noqa: E402
from coder import llm as L  # noqa: E402
from tests.mock_api import MockAPI, note_of  # noqa: E402

DROP = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL",
        "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=("openai", "anthropic"), default="openai")
    ap.add_argument("--model", default="")
    ap.add_argument("--notes", default=str(ROOT / "data" / "dev_notes.jsonl"))
    a = ap.parse_args()
    coder = Coder.load()
    api = MockAPI(answer=lambda body: coder.predict(note_of(body))[:1])
    env = {k: v for k, v in os.environ.items() if k not in DROP}
    env[L.KEYS[a.provider]] = "sk-fake"
    env["CODER_OPENAI_URL"], env["CODER_ANTHROPIC_URL"] = api.openai_url, api.anthropic_url
    if a.model:
        env["CODER_MODEL"] = a.model
    out = ROOT / "out" / "mock_predictions.jsonl"
    t = time.monotonic()
    try:
        p = subprocess.run([sys.executable, "-m", "coder", a.notes, str(out)], cwd=ROOT, env=env,
                           capture_output=True, text=True, encoding="utf-8")
    finally:
        api.close()
    took = time.monotonic() - t
    print(p.stderr.strip())
    print(f"mock run: exit {p.returncode}, {took:.1f} s, {len(api.requests)} requests")
    m = re.search(r"model (\S+) .*?, (\d+) notes, ~(\d+)\+(\d+) tokens", p.stderr)
    if m:
        model, user_tok, sys_tok = m.group(1), float(m.group(3)), float(m.group(4))
        for n in (60, 300):
            print(f"projected cost of {n} notes on {model}: ${L.project(model, n, user_tok, sys_tok):.3f}")
        pick = L.choose({a.provider}, 300, user_tok, sys_tok, 0.90, a.model or None)[0]
        print(f"300 notes would use {pick}: projected ${L.project(pick, 300, user_tok, sys_tok):.3f}")
    subprocess.run([sys.executable, "score.py", "--gold", a.notes, "--pred", str(out),
                    "--mms", str(ROOT / "data" / "mms-2026-01.json")], cwd=ROOT)
    return p.returncode


if __name__ == "__main__":
    sys.exit(main())
