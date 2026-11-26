# Online LLM path

The offline coder answers every note first and writes the output file.
The online step only upgrades those answers.
Any failure, at any point, keeps that note's offline answer.
The code is in `coder/llm.py` (clients, spend cap, model choice), `coder/prompt.py` (prompt, schema, validation) and `coder/__main__.py` (`code_online`).

## Per-note flow

1. Retrieve 40 candidates with `coder.candidates(text, 40)` and detect the note language from the titles that matched.
2. Build the candidate tree: each candidate under its parent category, with every child of that category, including the residual `.Y` and `.Z` codes and the WHO coding notes.
   At most 45 codes and 12 children per group are shown.
   For a non-English note each title also shows the title in the note language.
3. Call 1: the static system prompt (cacheable, with 5 invented worked examples, none taken from dev or held-out notes) plus the note (cut at 6000 characters) and the tree.
4. The model answers `language`, `primary_english`, `qualifiers`, `codes` (one to three, copied from the list), `search` and `confidence`.
5. Only when `search` is filled or `confidence` is `low`, and budget and time allow, a second round retrieves again on `primary_english` plus `search`, merges the candidates and asks once more.
   The second round cannot search again.
6. `finalize` keeps only codes that were shown and exist in `mms-2026-01.json`, runs the specificity walk on non-leaf codes, removes duplicates and pads to three from the offline ranking.
   If nothing survives, the offline answer stays.

Notes are sent least sure first (smallest gap between the two best offline candidates), so if time or money runs out the remaining notes are the ones the offline coder was surest about.

## Request formats

- OpenAI: chat completions with a strict `json_schema` response format, `max_completion_tokens` 800 and `reasoning_effort` `none` (or `minimal` / temperature 0 for older models).
- Anthropic: messages with a forced tool `answer` (`strict: true`), the system prompt as a cached block, and thinking disabled.
- A 400 that names a known unsupported parameter (temperature, `max_completion_tokens`, a reasoning effort value, thinking) is fixed and retried at no cost, and the fix is remembered for that model.

## Models and prices

Prices are US$ per 1M tokens, checked on the provider pricing pages on 2026-11-26.

| Model | Tier | Input | Cache write | Cache read | Output |
|---|---|---|---|---|---|
| gpt-6.1-terra | 3 | 1.00 | 1.00 | 0.05 | 5.00 |
| claude-haiku-5-5 | 2 | 0.10 | 0.125 | 0.01 | 0.50 |
| gpt-6-luna | 2 | 0.10 | 0.125 | 0.01 | 0.50 |
| gpt-5.6-luna | 1 | 0.20 | 0.20 | 0.02 | 1.20 |
| claude-haiku-4-5 | 1 | 1.00 | 1.25 | 0.10 | 5.00 |
| gpt-5-mini | 0 | 0.25 | 0.25 | 0.025 | 2.00 |
| gpt-4.1-mini | 0 | 0.40 | 0.40 | 0.10 | 1.60 |
| gpt-4o-mini | 0 | 0.15 | 0.15 | 0.075 | 0.60 |

The Haiku 5.5 tokenizer counts about 30% more tokens, which the projection and the reservation include.
A model that is not in the table (for example through `CODER_MODEL`) is charged at an Opus-level guess of 4 / 5 / 4 / 20.
The tier ranking is my judgement of capability for this task, not a measurement.

Model choice: project the cost of the run as 1.5 calls per note, each with the measured average prompt size and 300 output tokens, and take the highest tier that fits within half the cap.
Ties go to the cheaper model, which is also how the provider is picked when both keys are set.
The other fitting models are the fallbacks; a 404 moves to the next one, a 401 or 403 drops that provider.
If nothing fits, the cheapest model runs and the ledger stops it at the cap.

Projected cost with the measured prompt size (about 800 user and 2490 system tokens):

| Model | 60 notes | 300 notes |
|---|---|---|
| gpt-6.1-terra | $0.238 | $1.111 |
| gpt-6-luna | | $0.117 |
| claude-haiku-5-5 | $0.029 | $0.132 |
| gpt-5.6-luna | | $0.26 |
| gpt-4o-mini | | $0.222 |
| gpt-5-mini | | $0.393 |
| gpt-4.1-mini | | $0.48 |
| claude-haiku-4-5 | | $1.172 |

So 300 notes run on gpt-6-luna with an OpenAI key or both keys, and on claude-haiku-5-5 with only an Anthropic key.

## Guards

- Hosts: only `https://api.openai.com/v1/chat/completions` and `https://api.anthropic.com/v1/messages`.
  `OPENAI_BASE_URL` and `ANTHROPIC_BASE_URL` are ignored on purpose.
- Proxy: an explicit `ProxyHandler` built from `HTTPS_PROXY` / `https_proxy`, honouring `NO_PROXY`.
  Without a proxy the handler is empty, so urllib never picks another proxy from the environment.
- Preflight: one TCP connect to the proxy (or the host) with a 5 s timeout.
  If it fails, the run prints `API not reachable, offline answers only` and stops the online step.
- Budget: every call reserves its worst case (input estimated high from the characters at the higher of the input and cache write price, plus 800 output tokens) in a shared ledger before it is sent, and settles to the billed usage after.
  A call that would push the total past the cap is not sent.
  A timed-out call is charged at its reservation, since it may still be billed.
- Retries: 429, 5xx and transport errors are retried up to 5 times with exponential backoff and jitter, honouring `Retry-After`.
- Breaker: 5 consecutive transport failures stop all further calls.
- Time: no new call starts after the deadline, 3000 s after the process started, which leaves 10 minutes of the 60 for the last calls and the final write.
- Write as you go: the output file is rewritten atomically every 10 answers or every 10 s, and once at the end.

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | unset | which providers may be used |
| `HTTPS_PROXY`, `NO_PROXY` | unset | proxy for the API hosts |
| `CODER_BUDGET_USD` | 0.90 | hard spend cap for the run |
| `CODER_MODEL` | unset | force one model, no fallbacks |
| `CODER_DEADLINE_S` | 3000 | seconds after start when no new call may begin |
| `CODER_WORKERS` | 8 | concurrent requests |
| `CODER_FLUSH_S` | 10 | seconds between output rewrites |
| `CODER_OPENAI_URL`, `CODER_ANTHROPIC_URL` | unset | test only: point the clients at a local mock |

## Testing without a key

`tests/mock_api.py` is a local stand-in for both APIs.
`tests/test_llm.py` covers the request formats, usage accounting, 404 and 401 fallbacks, 400 parameter fixes, 429 and 5xx retries, timeouts and the breaker, malformed and refused answers, the budget refusal, the ledger under threads, the deadline, ignored base URLs, proxy selection and the preflight.
`tests/test_online.py` covers the prompt builder, answer validation and the CLI online step: a dead proxy, a full mock run, invalid answers, a zero deadline, server errors and the model override.
A `tests/conftest.py` fixture removes real keys and base URLs from every test.

`python scripts/mock_run.py [--provider openai|anthropic] [--model M]` runs the real CLI over the dev notes against the mock, which answers with the offline top code.
The score must then equal the offline score; the run shows prompt sizes, call counts, cache use and projected cost.

Measured on 2026-11-26:

- OpenAI mock: gpt-6.1-terra chosen for 60 notes, 60 answers from 60 calls, 0 second rounds, $0.076 by mock usage, 144137 of 194603 input tokens cached, 55 s, 67.5/75.
- Anthropic mock: claude-haiku-5-5 chosen, $0.008, 58.5 s, 67.5/75.
- Docker, no key: 60 rows, 67.5/75, 19 s.
- Docker, fake key and an unroutable proxy: offline answers only, 60 rows, 67.5/75, 26 s.

## Not measured

Real-model accuracy is unmeasured, since there was no key.
The mock reports usage as characters divided by 4, so the real cost per call may differ; the ledger uses the billed usage at run time.
