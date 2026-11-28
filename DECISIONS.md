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
- **Chosen:** release files now; an optional fetcher for index terms that uses official credentials if they are provided (never built, see entry 17). Using the browser's obfuscated token was rejected: it sidesteps WHO's access control and could break at any time.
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

### 6. 2026-11-26 14:08 · Retrieval design and weights
Commit: `Add ICD-11 tree loading, text normalisation and retrieval index`

- **Options:** BM25 over titles only; BM25 plus char n-gram cosine; dense embeddings (ruled out by the stdlib-only runtime).
- **Chosen:** BM25 over the 11-language titles, with parent titles at weight 0.3 and block titles at 0.15 so a terse child title still matches the words of its category, multiplied by a query-coverage factor. A char 4-gram cosine at weight 0.3 catches spelling variants and inflections across languages. The query is the note after negation blanking, with focus segments (assessment headers 1.0, spoken diagnosis cues in clinician turns 0.9, other 0.6) and the body at 0.2, decaying per clause.
- **Why:** the diagnosis is almost always stated in an assessment line or a spoken cue, so weighting those beats any lexicon; parent and block context come from the release itself rather than from dev notes.
- **Chosen weights:** chapters 25 and 26 at 0.5 and chapter 23 at 0.7, since external-cause and supplementary codes are rarely the main code. Chapters 18 (pregnancy) and 19 (perinatal) are boosted to 1.25 and 1.2 only when the note mentions pregnancy or a newborn, and damped to 0.5 and 0.4 otherwise. Age words are added at 0.3. Suspected diagnoses written as "?X" are kept at 0.5 weight so a confirmed diagnosis ranks first.
- **Seen:** dev candidate recall @10/@20/@40/@60 went from 50/54/56/58 at baseline to 59/59/60/60.
- **Revisit:** a chapter-18 weight of 1.5 regressed dev, so the gate stays modest.

### 7. 2026-11-26 14:08 · Specificity policy
Commit: `Resolve retrieved residual categories from their parent`

- **Options:** report the retrieved code as is; always descend to the residual child; walk children using what the note documents.
- **Chosen:** from the retrieved category, step to a non-residual child only when the note documents its distinguishing words (words in its title minus the parent and words shared with siblings, at least 34% of them). Otherwise take the "without complication" child, then the `.Z` child, then a child titled "Unspecified" or "without specification", else stop. Blood pressure readings pick the BA00 subtype. A retrieved residual code is re-walked from its parent so retrieval noise cannot lock in "unspecified".
- **Why:** this follows the ICD-11 convention of coding to the most specific documented level and using the residual category only when the detail is missing.
- **Rejected:** prefix-stem matching in the walk (regressed a correct dev note).
- **Revisit:** some misses are a wrong residual against a documented child where the note words differ from title words (for example "congested" against "congestive").

### 8. 2026-11-26 14:08 · Dev score progression
Commit: `Down-weight suspected '?X' diagnoses in the query`

- **Seen:** dev (60 notes), score = 75 * (2/3 top1 + 1/3 top3):

| Change | top1 | top3 | Score /75 | Recall @10/@20/@40/@60 |
|---|---|---|---|---|
| Baseline | 0.617 | 0.717 | 48.7 | 50/54/56/58 |
| b0fc109 chapter gating, exclusions | 0.683 | 0.767 | 53.3 | 52/55/56/58 |
| 7046c7d + 44b519e walk and title wording | 0.833 | 0.883 | 63.8 | 57/57/58/58 |
| 08722a1 resolve residuals from parent | 0.850 | 0.917 | 65.4 | 57/57/58/58 |
| 1b866e9 "without specification" fallback | 0.867 | 0.917 | 66.2 | 57/57/58/58 |
| 2fa33c5 spoken diagnosis cues | 0.867 | 0.933 | 66.7 | 59/59/60/60 |
| f1459ff "?X" down-weighting | 0.883 | 0.933 | 67.5 | 59/59/60/60 |

- **Seen:** the reference offline dev score is 66.7; this coder reaches 67.5. Held-out aggregate (160 notes, scored once, never inspected per note): top1 0.606, top3 0.725, 16.1/25.
- **Seen:** index build 20 to 65 s depending on machine load, prediction about 66 ms per note, so build plus 300 notes stays well under 2 minutes.
- **Revisit:** the gap between dev and held-out shows the lexicon and cues still lean towards the dev style; the online LLM path is the planned remedy.

### 9. 2026-11-26 14:12 · Held-out set kept at 55% non-English, borderline golds kept
Commit: `Held-out evaluation set: 160 notes, 23 chapters, 12 languages`

- **Seen:** 160 notes over 23 chapters (6 to 8 each; none from 23, 25, 26), 12 languages plus code-switched Swahili-English. 88 notes (55%) are not English against a planned 40%. Styles: typed 62, short 56, ambient 42. Only one gold code (GA05.0) is shared with dev. Every gold code is in `mms-2026-01.json`.
- **Options:** regenerate to hit 40% non-English; drop the borderline notes; keep as written.
- **Chosen:** keep as written. The brief says slice B is where non-English notes are, so over-weighting them is the safer error. Borderline golds (ME05.0 vs DD91.1, AA3Z, BB20.Z, 8A00.0Z, FA92.0Z, and QA13 vs QE13) are listed in `eval/README.md` and stay as written, so the score is not tuned by editing gold.
- **Revisit:** a second independent writer, to measure how much the set reflects one author's style.

### 10. 2026-11-26 14:12 · Docker image without a pip step
Commit: `Docker image and compose service for the graded run`

- **Options:** install SDKs in the image; ship a prebuilt index pickle; stdlib only with the index built at start-up.
- **Chosen:** `FROM python:3.13-slim`, copy `data/` and `coder/`, entrypoint `python -m coder`. `./in` and `./out` are mounted; API keys and both cases of the proxy variables pass through; `SSL_CERT_FILE` is deliberately not passed, since a host path is meaningless in the container. `.dockerignore` keeps `eval/`, tests and docs out.
- **Seen:** image 211 MB; the exact brief command on dev wrote 60/60 rows, 0 invalid codes; index build was 72 s inside Docker Desktop on this laptop against about 20 s native.
- **Surprising:** under Git Bash on Windows, `/in/notes.jsonl` is rewritten to a Windows path unless `MSYS_NO_PATHCONV=1` is set. This is a host shell quirk, not an image bug.
- **Revisit:** prebuild the index at image build time if start-up ever matters against the 60 minute cap.

### 11. 2026-11-26 14:44 · Providers, models and verified prices
Commit: `Add stdlib OpenAI and Anthropic client with spend cap, retries and breaker`

- **Options:** one fixed cheap model; one fixed strong model; a ranked list chosen at run time from the keys present and the projected cost.
- **Chosen:** a ranked list of 8 models with prices checked on the provider pages on 2026-11-26 (table in `docs/LLM.md`). The highest tier projected within half the $0.90 cap wins; ties go to the cheaper model, which also picks the provider when both keys are set. For 300 notes that is gpt-6-luna ($0.117 projected) or, with only an Anthropic key, claude-haiku-5-5 ($0.132). `CODER_MODEL` overrides.
- **Why:** half the cap leaves room for second rounds, retries and a wrong estimate; the stronger models only pay off when the run is small.
- **Seen:** gpt-6.1-terra projects to $1.111 for 300 notes, over the whole cap, but $0.238 for 60, so a dev-sized run would use it.
- **Surprising:** the Haiku 5.5 tokenizer counts about 30% more tokens, enough to make it slightly dearer than gpt-6-luna at equal list prices.
- **Revisit:** the tier ranking is a judgement, not a measurement; rank by real accuracy once a key is available. Model names may change by grading time; 404 moves to the next model.

### 12. 2026-11-26 14:44 · Prompt: grouped candidates, listed codes only, one optional second round
Commit: `Add online coding step: grouped candidate prompt, validated answers, write as you go`

- **Options:** a flat candidate list; free-typed codes allowed; always two calls (extract, then choose); one call with a grouped tree and an optional search round.
- **Chosen:** one call per note over a tree of at most 45 codes (parent, every child with `.Y`/`.Z`, coding notes, titles in the note language), strict schema or forced tool output, codes must be copied from the list. A second round runs only if the model fills `search` or answers `low` confidence. The system prompt is static and cacheable, with 5 invented examples in 5 languages; no dev or held-out note is used.
- **Why:** most offline errors are the wrong level of specificity, which siblings make visible; listed codes only rules out ICD-10 shaped or invented codes; one call halves the spend against always two.
- **Seen:** about 800 user and 2490 system tokens per prompt on dev; in the mock run 74% of input tokens were cache reads.
- **Revisit:** the 45-code cap and the second-round trigger are untuned without real answers.

### 13. 2026-11-26 14:44 · Budget and time policy
Commit: `Add stdlib OpenAI and Anthropic client with spend cap, retries and breaker`

- **Options:** count spend after each call; reserve a fixed amount per call; reserve the worst case and settle to billed usage.
- **Chosen:** each call reserves its worst case (high input estimate at the higher of input and cache write price, plus 800 output tokens) in a shared, locked ledger and settles to the billed usage; a call that could cross `CODER_BUDGET_USD` (0.90) is not sent. Timed-out calls are charged at the reservation. No new call starts 3000 s after process start; 8 workers.
- **Why:** with 8 concurrent workers, counting after the fact can overshoot the provider's $1 cap; the reservation makes overshoot impossible by construction.
- **Seen:** the thread test with 100 concurrent reservations never passes the cap.
- **Revisit:** shrink `MAX_OUT` once real answer lengths are known, which would let more calls fit near the cap.

### 14. 2026-11-26 14:44 · Write as you go, least sure notes first
Commit: `Add online coding step: grouped candidate prompt, validated answers, write as you go`

- **Options:** write once at the end; append per answer; rewrite the whole file atomically at intervals.
- **Chosen:** the offline file is written before any call; then the file is rewritten atomically every 10 answers or every `CODER_FLUSH_S` (10 s), and once at the end. Notes are sent in order of the smallest gap between the two best offline candidates.
- **Why:** a kill at any moment leaves a complete, valid file; if time or money runs out, the notes left on offline answers are the ones the offline coder was surest about.
- **Revisit:** nothing planned.

### 15. 2026-11-26 14:44 · Failure handling and network surprises
Commit: `Add stdlib OpenAI and Anthropic client with spend cap, retries and breaker`

- **Options:** trust the default urllib proxy handling; build the proxy explicitly with a preflight check.
- **Chosen:** fixed official hosts only (`*_BASE_URL` ignored; `CODER_*_URL` for tests), an explicit `ProxyHandler` from `HTTPS_PROXY` honouring `NO_PROXY`, a 5 s TCP preflight, retries with backoff and `Retry-After` for 429, 5xx and transport errors, a breaker after 5 consecutive transport failures, 404 to the next model, 401/403 drops the provider, known 400 parameter errors fixed and remembered. Any exception keeps the offline answer.
- **Seen:** Docker with a fake key and an unroutable proxy printed `API not reachable, offline answers only`, wrote 60/60 rows at 67.5/75, and took 26 s against 19 s with no key.
- **Surprising:** `ProxyHandler({})` registers no proxy methods but still replaces the default handler that reads the environment, which is exactly what is wanted. urllib capitalizes header names (`X-api-key`), so the tests compare lowercased. On Windows a refused local connect takes about 2 s rather than failing at once. `float(env.get(x) or 3000)` silently treated `CODER_DEADLINE_S=0` as unset; the default is now a string.
- **Revisit:** real-model accuracy is unmeasured; the mock reports usage as characters divided by 4.

### 16. 2026-11-26 15:05 · Clean-clone verification and malformed-line salvage
Commit: `Salvage the text of malformed input lines, and ids with bad escapes`

- **Options:** trust the unit tests and the earlier Docker run; run the exact brief command from a fresh `git clone` with normal, fake-key, 300-note and malformed inputs.
- **Seen:** from a fresh clone, no key: 60/60 rows, 67.5/75, 33 s wall (index 21 s, 77 ms/note). Fake `OPENAI_API_KEY` with `HTTPS_PROXY=http://10.255.255.1:3128`: `API not reachable, offline answers only`, 60/60 rows, 67.5/75, 36 s, no call sent so $0. 300 notes (dev x5, unique ids): 300/300 rows, 39 s wall, 57 ms/note.
- **Failure found:** a malformed line (cut mid-text, trailing comma) kept its id but got no codes, so it scored 0 with most of its text readable; an id holding a bad `\u` escape was dropped. The unit test asserted the empty answer, so the suite was green.
- **Chosen:** salvage the text after `"text": "` up to the closing quote or the end of the line, undo JSON escapes (lone surrogates become U+FFFD), and keep a bad-escape id as written. Salvaged dev lines now get the same codes as the intact lines. pyflakes also found two lexicon keys overridden by later entries; the dead ones were dropped with no behaviour change.
- **Revisit:** a line with no `"text"` key at all still gets an empty answer; coding the raw line would be a guess.

### 17. 2026-11-26 15:05 · README: hidden-score estimate and what is claimed
Commit: `README, clean-clone results and final decisions`

- **Options:** quote dev and held-out as the estimate; give a range discounted for dev tuning and for the held-out set being cleaner than real notes; give an online number.
- **Chosen:** an offline range of about 67 to 79 / 100 (55 to 63 core, 12 to 16 generalisation), and no number for the online path, since no key was available and only a mock API was used.
- **Seen:** `docs/DESIGN.md` described a `scripts/fetch_who_terms.py` that was never written; the line now says the fetcher was planned but not built.
- **Revisit:** measure the online path on dev and held-out as soon as a key is available, and replace the estimate.

### 18. 2026-11-28 11:20 · No embeddings, no LangChain, no chunking
Commit: `Log decision: no embeddings or LangChain`

- **Options:** a multilingual sentence encoder shipped in the image (vectors for the 18,375 titles built at image build time); embeddings through an API; LangChain or a similar framework around retrieval and prompts; the current word and character matching.
- **Chosen:** keep BM25 plus char 4-gram cosine, own prompt code, no framework, and no chunking.
- **Why:**
  - The brief requires an answer for every note with no key, so API embeddings cannot be the floor.
  - A local encoder needs a runtime such as ONNX or PyTorch plus weights, which means a pip step, a much larger image than 211 MB, and a slower start on 8 CPUs with no GPU. Runtime network access is limited to the two LLM hosts, so weights would have to be committed or baked in.
  - The corpus is 18,375 short titles, not documents, so chunking has nothing to split. Parent and block titles already supply the surrounding context.
  - A framework would replace a few dozen lines of our own code and add a dependency (see #5).
- **Cost:** weaker meaning match across languages and synonyms (a note saying "heart attack" against a title saying "myocardial infarction") unless the lexicon or the LLM covers it. The dev to held-out gap (67.5/75 to 16.1/25) is partly this. Size and speed of an encoder here are not measured.
- **Revisit:** first candidate is a small multilingual encoder as a third score next to BM25 and char n-grams, built on a separate branch and judged on the held-out set. Same item as the revisit in #1.

### 19. 2026-11-28 14:50 · Experiment (branch `encoder`): multilingual-e5-small as a third retrieval score
Commits: `Optional sentence-encoder score next to BM25 and char n-grams`, `Build encoder vectors in the image; failures leave the stdlib image`
Code: branch `encoder` only (kept in the bundle); main records the experiment here and runs without it.

- **Options:** intfloat/multilingual-e5-small or sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, both with official ONNX exports and the same size; fp32 or the int8 export; vectors committed or built in the image; PyTorch was ruled out for image size.
- **Chosen:** multilingual-e5-small, revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`, `onnx/model.onnx` (fp32, 470 MB) and `onnx/tokenizer.json`, SHA-256 checked.
  License MIT, which allows redistribution in the image with the notice.
  Runtime packages pinned in `requirements-enc.txt` and installed with `--no-deps`: numpy 2.5.5, onnxruntime 1.32.0, tokenizers 0.23.3, flatbuffers, packaging, protobuf.
  tokenizers' own dependency on huggingface_hub is only for downloads, so it is left out.
- **Integration:** `coder/encoder.py` loads lazily and optionally; any missing package or file gives one stderr warning and the stdlib path, unchanged.
  In `_scores` the 200 codes nearest by cosine get `EMB_W * (cosine - 200th cosine)`, so codes with no word or n-gram match can enter the candidate set.
  The query is the non-negated focus text BM25 sees, with the e5 prefix `query: `; codes are `passage: <English title>`.
- **Where vectors are built:** a Dockerfile `RUN` step (18,375 x 384 float16, 14 MB), not committed.
  The model has to be fetched at build time anyway to encode queries, so committing vectors would only save build minutes while adding a binary that must be rebuilt with any model change.
  Both encoder steps end in `|| echo`, so a failed pip install or download leaves a working stdlib image rather than a failed build.
- **Seen (feasibility on this machine):** pip from PyPI and downloads from huggingface.co work on the host with the Netskope CA.
  Inside `docker build` both fail TLS unless the CA is passed as the optional BuildKit secret `ca`; a Windows path in `--secret src=C:/...` made BuildKit hang until `DeadlineExceeded`, a relative path works.
  Without the secret the build still succeeded in 22 s: 211 MB image, `encoder off` warning, 67.5/75 on dev, as on main.
  The laptop is a Snapdragon X Elite: host Python is x86-64 under emulation and Docker is linux/arm64 native, so all timings below are from Docker, and the x86-64 build and speed of the grading box are not verified here.
- **Seen (variants, dev and a no-notes cross-lingual check):** the check queries 300 random codes by their own French, Spanish, Russian, Chinese, Arabic and German titles and counts the English vector in the top 10.

| Code text, model | fr / es / ru / zh / ar / de @10 | Dev, best plateau |
|---|---|---|
| title + parent title, fp32 | 262 / 255 / 219 / 114 / 97 / 233 | 67.9 |
| title only, fp32 | 273 / 279 / 243 / 158 / 151 / 256 | 67.9, 68.3 at one cell |
| title only, int8 | 272 / 277 / 235 / 140 / 133 / 257 | 67.9 |

- **Chosen from that:** title only, since the parent title hurt every language; fp32, since int8 lost 18 Chinese and 18 Arabic hits for a 350 MB saving the brief does not reward.
  A min-max rescale (nearest code gets 1) lost on dev at every weight (64.6 to 67.1), because it gives a full point to the nearest code even when nothing matches well; the raw margin was kept.
  On dev, weights 0.5 to 2.0 at N of 100 to 400 all give 67.9; N=200, W=1.0 is the middle of that plateau.
- **Revisit:** see #20.

### 20. 2026-11-28 14:50 · Encoder results and verdict: not merged
Commit: `Log encoder experiment: not merged`

- **Seen:** two configurations run on the held-out set, chosen on dev beforehand; the third allowed run was not used.
  Held-out recall counts gold, a code whose specificity walk reaches gold, or a code with the gold's stem (`evaluate.py --recall`); baseline is recomputed with the same rule, so it differs slightly from earlier counts.

| Config | Dev /75 | Dev top1 / top3 | Dev recall @10/20/40/60 | Held-out /25 | Held-out top1 / top3 | Held-out recall @10/20/40/60 |
|---|---|---|---|---|---|---|
| main, no encoder | 67.5 | 0.883 / 0.933 | 59/59/60/60 | 16.1 | 0.606 / 0.725 | 129/129/134/136 |
| N=200, W=1.0 (dev plateau) | 67.9 | 0.883 / 0.950 | 59/59/60/60 | 16.1 | 0.606 / 0.725 | 129/130/134/136 |
| N=400, W=2.0 (dev best cell) | 68.3 | 0.883 / 0.967 | 59/60/60/60 | 16.2 | 0.613 / 0.725 | 129/130/135/136 |

- **Seen (cost, Docker on this laptop, 12 CPUs):** image 1.21 GB against 211 MB.
  Clean build 7 min 46 s against 22 s: pip 16 s, model download about 70 s, vectors 290 s.
  Start-up 13 to 14 s either way (one 29 s outlier without the encoder).
  Per note 97 against 63 ms on the 60 dev notes, and 234 against 50 ms on 300 notes (96 s against 52 s wall); the jump at 300 notes is unexplained.
  The exact brief command on dev wrote 60/60 rows and scored 67.9/75.
- **Build risk:** the build now needs pypi.org and huggingface.co.
  A failure cannot reject the submission, since both steps fall back, but it silently returns the main coder.
  The x86-64 wheels and the build time on 8 CPUs are not verified here.
- **Verdict:** not merged; #18 stands, now with numbers.
  The held-out gain is 0.0 at the dev-chosen setting and 0.1 (one note's top-1) at the dev-best one, inside noise, and the dev gain is one or two notes on a set already at 60/60 recall.
  Against that the image grows almost six-fold, the build gains two network dependencies and several minutes, and the runtime is no longer stdlib only (#5).
  A likely reason is that BM25 over the titles in 11 languages already covers most cross-language matches, and the encoder is weakest on Chinese and Arabic, where help was most wanted.
- **Revisit:** a larger multilingual encoder (e5-base or larger) might pay where e5-small does not, at a higher size and build cost.
  The encoder may matter more as a candidate source for the LLM path, which reads 40 candidates, than as a third score for the offline top 3.
