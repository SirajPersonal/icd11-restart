# ICD-11 coder

Reads consult notes (typed or ambient transcripts, any language) and proposes up to three ICD-11 MMS 2026-01 codes per note, best first.

## Run

```
docker compose run coder /in/notes.jsonl /out/predictions.jsonl
```

- Reads `./in/notes.jsonl` (`{"id", "text"}` per line) and writes `./out/predictions.jsonl` (`{"id", "codes"}` per input id).
- Keys are optional: with `OPENAI_API_KEY` and/or `ANTHROPIC_API_KEY` (and `HTTPS_PROXY`) an LLM upgrades the offline answers, otherwise the offline answers stand.
- Under Git Bash on Windows, `export MSYS_NO_PATHCONV=1` first, or `/in/...` is rewritten to a Windows path.
- The image is `python:3.13-slim` plus the repo, standard library only, with no pip step.
- Tests: `pip install -r requirements-dev.txt && python -m pytest`.

## Approach

1. Offline, for every note: find the diagnosis text (assessment lines, spoken cues), blank negated mentions, and rank all 18,375 codes with BM25 plus char 4-gram cosine over titles in 11 languages with parent and block context.
2. A specificity walk then steps to the child the note documents, or to the residual (`.Z`) child when it does not.
3. The offline file is written before any API call.
4. With a key, one call per note shows the model a tree of at most 45 retrieved codes with siblings and coding notes; it must copy codes from that list, and answers are validated and specified again.
5. Spend is reserved per call against a $0.90 cap, no new call starts after 50 minutes, and the file is rewritten atomically as answers land.

Details: `docs/DESIGN.md`, `docs/LLM.md`, `DECISIONS.md`.

## Scores

- Dev (`score.py`, offline): top1 0.883, top3 0.933, **67.5 / 75**.
- Held-out (160 notes, slice B style, offline): top1 0.606, top3 0.725, **16.1 / 25**.
- Hidden estimate, offline: about 55 to 63 / 75 on the core slice (dev is where the rules were tuned, so I expect it to drop) and 12 to 16 / 25 on generalisation (the held-out notes are cleaner than real ones), so roughly 67 to 79 / 100.
- With a key I expect higher, mostly on specificity and non-English notes, but this is unmeasured: no key was available, so the online path was only tested against a local mock API.

## Data added

- WHO ICD-11 MMS 2026-01 release files (`icdcdn.who.int/static/releasefiles/2026-01/`, simple tabulation) in 11 languages (en, fr, es, pt, de, ru, ar, zh, tr, uz, cs), parsed by `scripts/build_who_data.py` into `data/who/`: hierarchy, block titles, coding notes and translated titles.
- WHO index terms and inclusions are only in the credentialed API, so they are not used.
- A hand-written lexicon of abbreviations and lay terms (`coder/lexicon.py`).

## Evaluation beyond dev

- `eval/heldout_notes.jsonl`: 160 notes over 23 chapters and 12 languages (55% non-English), written by a separate agent that never saw the coder, with gold checked against the release (`eval/README.md`); it is scored only in aggregate, never inspected per note.
- `scripts/evaluate.py` reports both scores, timing and candidate recall; `scripts/mock_run.py` runs the online path end to end against a mock API.
- 68 unit tests, including budget, deadline, proxy, breaker and malformed input.
- Clean-clone runs of the exact command: 60 notes in 33 s, 300 notes in 39 s, a fake key behind an unroutable proxy falls back in 36 s with every row written and $0 spent.

## Where the AI tooling was wrong

The AI-written CLI salvaged the id of a malformed input line (for example a line cut mid-text) but wrote it with no codes, so the note scored 0 although most of its text was readable.
Its own unit test asserted exactly that behaviour (`("b", None)`), so the suite was green.
A clean-clone run with a hand-made malformed file showed it, plus a lost id whose string held a bad `\u` escape.
Fixed in `c6cad90`: the readable text is salvaged and coded, and the test now asserts the codes.
The lesson: tests written by the same tool share its blind spots, so the end-to-end run is the check that counts.

Hours: owner to fill in (agent wall-clock from first to last commit: 3.7 h)
