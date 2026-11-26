# LLM path: design

The offline coder answers every note first.
The LLM path only upgrades answers, and every code it returns is validated, specified and padded from the offline ranking.

## Where this aims to beat the earlier reference solution

The reference used two calls per note on every note (an English extraction, then a choice over about 40 candidates) and allowed the model to return a code outside the candidate list "if certain".
It was never measured with a real key.
The choices below are each justified on their own, not by imitation.

| Topic | Reference | This design | Why |
|---|---|---|---|
| Grounding | could free-type a code not in the list | must choose from shown candidates; if none fits it asks for a search instead | free-typed codes are the main way LLMs pick ICD-10-shaped or wrong-level codes |
| Calls per note | always 2 | 1, plus a bounded second round only when the model asks for a search or offline confidence is low | about half the spend, which pays for a stronger model or a second opinion on hard notes |
| Candidate view | flat list with parent | grouped as a small hierarchy: parent, then every child including `.Y`/`.Z`, with WHO coding notes | the hardest errors are wrong specificity level, which a tree makes visible |
| Languages | English titles only | candidates retrieved with titles in 11 WHO languages; the model also gets the English title | non-English notes retrieve well before any call |
| Output format | free JSON, parsed | OpenAI strict JSON schema; Anthropic forced tool call | no parse failures, no wasted calls |
| Coding rules | 8 rules | ICD-11 conventions grouped by chapter, with worked examples that are not dev notes | covers the 75 notes from any chapter |
| Cost | fixed worst-case reservation | reservation plus prompt caching (static prefix first) | caching cuts input cost on the shared prefix |

## Per-note flow

1. Offline: `candidates(text, k)` and `predict(text)`. Write the offline file.
2. Expand the candidate set: for each top hit add its parent, its children and its `.Y`/`.Z` siblings, capped at about 45 codes, grouped by parent.
3. Call 1 (choose): system prompt (static, cacheable) plus the note and the grouped candidates.
   The model returns: `language`, `primary_english` (the diagnosis in English, as specific as the note supports), `qualifiers` (organism, site, acuity, severity, type, pregnancy, age group), `codes` (up to 3 from the list, best first), `search` (English ICD-style terms, filled only if no listed code fits), and `confidence` (high/medium/low).
4. If `search` is set, or confidence is low and budget and time allow: retrieve again on `primary_english` plus `search`, merge the candidates, and run call 2 with the same schema. Call 2 cannot search again.
5. Validate: drop codes not in `mms-2026-01.json`, run the specificity walk on non-leaf codes, de-duplicate, pad to 3 from offline.
6. Rewrite the output file atomically.

## Guards (from BRIEF.md)

- Budget: one $1 cap across both providers; the API refuses calls past it. Reserve the worst-case cost of each call before sending it (input tokens estimated from characters, output capped by `max_tokens`), settle the actual usage after, and never start a call that could push the total past a cap of $0.90.
- Time: 60 minutes for 300 notes. No new LLM work after 50 minutes; per-call timeout; 8 to 16 concurrent workers.
- Network: only `api.openai.com` and `api.anthropic.com` through `HTTPS_PROXY`. Calls use `urllib` with a `ProxyHandler` built from the environment, so the proxy is honoured explicitly.
- Failure: model fallback list per provider (404 or unknown-model moves on); a 400 that names an unsupported parameter is retried once without it at no cost; circuit breaker after a run of consecutive failures; any exception keeps the offline answer.
- Keys: use whichever key is set; if both are set, prefer the cheaper capable model for the main pass.

## Models and prices

Prices and model names change; the table lives in one file and the defaults are a fallback list.
I'm not certain the prices below are current; they are list prices as I last knew them and must be checked against the provider pages before submission.

| Model | Input $/M | Output $/M |
|---|---|---|
| gpt-4.1-mini | 0.40 | 1.60 |
| gpt-4o-mini | 0.15 | 0.60 |
| claude-haiku-4-5 | 1.00 | 5.00 |

## Testing without a key

A local mock server for both APIs (chat completions and messages) covering success, 404 model, 400 parameter, 429/5xx, timeouts, malformed bodies, and usage accounting.
The real `docker compose run` command is also run with a fake key and an unreachable proxy, which must give offline answers for every note and $0 spent.
Real-model accuracy stays unmeasured unless a key is provided, and the README must say so.
