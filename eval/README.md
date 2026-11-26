# Held-out eval set (slice B)

`heldout_notes.jsonl` has 160 synthetic consult notes for measuring generalisation beyond the 60 dev notes.
Every line has `slice: "B"`, so `score.py` scores it as the 25-point generalisation slice.

## Method

- The notes were written by an LLM agent that was kept isolated from the coder: it did not read `coder/`, `scripts/`, `data/who/` or `tests/`, or any other ICD project.
- The agent read only `BRIEF.md`, `score.py`, `data/dev_notes.jsonl` (to avoid reusing dev golds) and `data/mms-2026-01.json`.
- Notes are stored as data in `make_heldout.py`.
  The script checks that every gold code is in MMS and is a leaf, checks that ids are unique, reports dev-gold reuse, prints counts and writes the JSONL.
- `python eval/make_heldout.py --review` prints each gold's title, parent, siblings and children.
  Every gold was reviewed this way.
  The review changed the gold on 4 notes: one more specific code (POAG to high-pressure POAG) and 3 notes that now accept a second equally supported code (salpingitis/PID, vasovagal syncope, ATFL sprain).
- Gold follows the brief: the most specific code the note supports, and `.Z` where the note lacks the detail.
- Distractors are included on purpose: negated differentials, comorbidities, drugs and vitals.
- One note (1%) shares a gold code with the dev set.

## Counts

- Chapters (01-24, no 23): 01 7, 02 7, 03 6, 04 6, 05 7, 06 8, 07 7, 08 7, 09 8, 10 7, 11 8, 12 7, 13 7, 14 7, 15 7, 16 7, 17 6, 18 7, 19 7, 20 7, 21 7, 22 7, 24 6.
- Languages: en 72, es 11, fr 11, sw 11, ar 10, pt 9, hi 8, zh 7, de 6, ru 4, tr 4, hi-Latn 4, sw-en 3 (55% non-English).
- Styles: typed_consult 62, short_consult 56, ambient_transcript 42.
- Gold count: 1 code on 156 notes, 2 codes on 4 notes.

## Biases

- These are LLM-written notes, not real clinic notes.
  They are cleaner than real notes: almost every note states its diagnosis explicitly, and transcripts have no crosstalk or ASR errors.
- The gold codes reflect one author's choices, checked only against MMS titles and the code hierarchy, not against the WHO coding rules or inclusion terms.
  Borderline cases include constipation (ME05.0 vs DD91.1), otitis externa (AA3Z), pericarditis (BB20.Z), Parkinson disease (8A00.0Z) and axial spondyloarthritis (FA92.0Z).
- Non-English text was written by the same model, so it is fluent but may not match how clinicians in those regions really write.
- The language and chapter mix is the author's guess; the hidden slice-B mix is unknown.
- With 160 notes, one note is worth about 0.6 points of top-1 accuracy, so small score differences are noise.
