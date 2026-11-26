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
