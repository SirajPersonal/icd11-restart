# Decisions log

Kept as the work goes, committed with the change it describes.
Times are IST (UTC+05:30).

---

### 1. 2026-11-26 12:40 · Build independently; retrieval + LLM choice, offline-first
Commit: `Design, plan and decision log`

- **Options:** fine-tune a classifier; ask an LLM for codes directly; retrieve real candidates then let an LLM choose; rules only.
- **Chosen:** retrieval over the release, with an LLM choosing among candidates when a key works, and a full offline coder as the floor.
- **Why:** 60 labelled notes cannot train a classifier over 18,375 codes. LLMs misremember ICD-11 codes (ICD-10 habits), so a free-typed code is risky; retrieval keeps every answer valid. The brief requires an answer for every note with no key.
- **Revisit:** a small multilingual embedding model shipped in the image.

### 2. 2026-11-26 12:40 · WHO data: public release files, not the API
Commit: `Design, plan and decision log`

- **Seen:** `icdcdn.who.int/static/releasefiles/2026-01/` serves the full tabulation with titles in 11 languages (en, fr, es, pt, de, ru, ar, zh, tr, uz, cs) without credentials. Index terms and inclusions are only in the `id.who.int` API, which needs OAuth credentials.
- **Options:** register for WHO API credentials; use the token the WHO browser fetches for itself; release files only.
- **Chosen:** release files now; an optional fetcher for index terms that uses official credentials if they are provided. Using the browser's obfuscated token was rejected: it sidesteps WHO's access control and could break at any time.
- **Revisit:** fetch index terms with registered credentials; they are the largest remaining offline gain.

### 3. 2026-11-26 12:40 · Held-out evaluation written by a separate agent
Commit: `Design, plan and decision log`

- **Why:** a held-out set written by the same hand that writes the lexicon measures the lexicon, not generalisation.
- **Chosen:** a separate agent with no access to the coder writes notes across all chapters and 10+ languages, with gold checked against the release. The coder is never tuned on a specific held-out note.

### 4. 2026-11-26 12:50 · WHO tabulation parsed into two committed files
Commit: `WHO release data: tabulation in 11 languages`

- **Options:** commit the raw zips (~55 MB); parse the `.xlsx` (needs openpyxl); parse the `.txt` with stdlib into compact gzip JSONL.
- **Chosen:** stdlib parse of the `.txt` into `data/who/mms_en.jsonl.gz` (0.47 MB: 26 chapters, 788 blocks, 18,375 categories with parent, flags and 635 coding notes) and `data/who/titles_i18n.jsonl.gz` (2.03 MB). Chapters V and X (functioning, 17k extension codes) are dropped since they never score. Output is byte-identical across rebuilds (gzip mtime 0).
- **Seen:** every one of the 18,375 scoring codes is in the English tabulation with the same title, URI, leaf and residual flag, and the 01-26 tabulation has no extra codes. Parents resolve for 19,163/19,163 rows via foundation URI (residual .Y/.Z rows have no foundation URI but do have a parent). 609 scoring codes carry a coding note. Translation coverage of scoring codes: tr 100%, pt 99.8%, fr/es/zh/cs 96.5%, uz 96.4%, ru/ar 95.6%, de 94.1%; the gaps are genuinely empty titles in WHO's files, not parse errors.
- **Surprising:** the `.txt` is not valid TSV for `csv`: records end in CRLF but unquoted coding notes contain bare LF, and in some languages CRLF too, so the parser joins physical lines until a record has all columns. Non-English files add a `TitleEN` column. Only English coding notes are kept.
- **Revisit:** translated coding notes and block titles, if multilingual retrieval needs more context.

### 5. 2026-11-26 13:22 · Standard-library-only runtime
Commit: `Add ICD-11 tree loading, text normalisation and retrieval index`

- **Options:** vendor SDKs plus numpy/scikit-learn/rapidfuzz for vectors and fuzzy matching; Python standard library only.
- **Chosen:** standard library only, targeting Python 3.13; pytest is a dev-only dependency in `requirements-dev.txt`.
- **Why:** the image must build from a clean clone with no pip step, Docker Hub and PyPI access is unreliable from the build network, and `urllib` honours `HTTPS_PROXY` for the online phase. BM25 and sparse char n-gram cosine are a few dozen lines with dicts, so numpy buys speed we do not need.
- **Revisit:** if index build time matters more than image simplicity, precompute the postings into a committed file.
