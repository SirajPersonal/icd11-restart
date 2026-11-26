# Design: ICD-11 coder

Goal: maximise `score.py` on 300 hidden notes (225 in-distribution, 75 from any chapter and language) under the brief's limits.
The limits are 8 CPU, 16 GB RAM, no GPU, 60 min, $1 of OpenAI/Anthropic, and no network at run time except those APIs via `HTTPS_PROXY`.

## Principles

- Every answer is a real code from `mms-2026-01.json`. Models choose among retrieved codes; they never free-type one that is not validated.
- The offline path is a complete coder, not a stub. It answers every note before any API call and is the floor if keys, proxy or budget fail.
- Generalisation beats dev-set fit. Dev notes are used for measurement; rules must be justified by ICD-11 conventions, not by a single dev note.
- Evaluation has an independent held-out set written by a separate agent that never sees the coder's code or lexicon.

## Data

All built ahead of time from public WHO release files and committed under `data/who/`:

- `SimpleTabulation-ICD-11-MMS-{en,fr,es,pt,de,ru,ar,zh,tr,uz,cs}` from `icdcdn.who.int/static/releasefiles/2026-01/`: titles in 11 languages, hierarchy (parent), block and chapter titles, coding notes.
- Index terms and inclusions (the `id.who.int` API) need WHO API credentials, which we do not have. `scripts/fetch_who_terms.py` supports them via `WHO_CLIENT_ID`/`WHO_CLIENT_SECRET`; the index merges the file if present.

## Pipeline per note

1. **Normalise**: Unicode NFKC, lowercase, accent-folded copy, script detection.
2. **Focus text**: find the diagnosis region (Assessment/Impression/Dx/"diagnosis is" lines in any listed language; in transcripts the clinician's concluding turns). Drop negated or excluded mentions ("malaria excluded", "no", "sin", "pas de", "无").
3. **Retrieve**: score every code with BM25 on word tokens plus TF-IDF on character n-grams over all titles (11 languages), parent/block context and a hand-written abbreviation table. Focus text is weighted above the whole note.
4. **Specify**: the grader rewards the most specific supported code. A non-leaf winner descends to a child whose distinguishing words are in the note, else to its `.Z` (unspecified) child, else to the "without complication" style default.
5. **LLM (if a key works)**: one call per note. Input: the note (any language) and ~40 candidate codes with titles and hierarchy context, from offline retrieval plus retrieval on the model's own English restatement when two calls are affordable. Output: up to 3 codes, best first, validated, specified and padded from offline.
6. **Write**: the full offline file is written first, then rewritten atomically as LLM answers land.

## Guards

- Budget: price table per model, worst-case reservation before each call, hard cap below $1.
- Time: no new LLM work after a deadline well inside 60 min; per-call timeouts; bounded concurrency.
- Failure: model fallback list; circuit breaker after consecutive failures; any exception keeps the offline answer.
- Input: malformed lines are salvaged by id where possible; every input id gets an output line.

## Evaluation

- `data/dev_notes.jsonl` (slice A) and `eval/heldout_notes.jsonl` (slice B, independent, all chapters, 10+ languages), both scored with the unmodified `score.py`.
- Unit tests for specificity, negation, budget, writer, fallback, and a no-key end-to-end run.
- The real `docker compose run` command run from a fresh clone.
