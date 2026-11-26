# Implementation plan

Each phase ends with tests passing, a DECISIONS.md entry for any real choice, and one or more commits.

| Phase | Output | Done when |
|---|---|---|
| 1. WHO data | `scripts/build_who_data.py`, `data/who/*.jsonl.gz` | Every code in `mms-2026-01.json` has its English title, parent chain and as many translations as WHO publishes. |
| 2. Held-out set | `eval/heldout_notes.jsonl` (written by an isolated agent) | 150+ notes, all 26 chapters represented, 10+ languages, all three styles, gold valid and most specific. |
| 3. Offline coder | `coder/` package, `scripts/evaluate.py` | Runs on dev + held-out through `score.py`; unit tests pass; offline-only dev score recorded. |
| 4. LLM path | providers, prompts, budget, deadline, writer | Mock-API tests for both SDKs, fallback, breaker, budget, atomic writes; cost per 300 notes estimated from real prompt sizes. |
| 5. Container | `Dockerfile`, `docker-compose.yml` | Exact brief command works from a fresh clone, with no key and with an unreachable proxy. |
| 6. Docs | README (one page), DECISIONS.md final | README covers the four required points. |
