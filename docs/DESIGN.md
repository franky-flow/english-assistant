# English Assistant v2 — Design

Status: draft, 2026-11-12. Branch: `v2` (replaces v1 in place at cut-over).

## 1. Goals

A self-hosted English tutor for Spanish speakers (the owner plus family and friends), built around a **learning loop**:

```
 Write / Lookup / Ask  ──►  entries + mistakes  ──►  cards  ──►  Review (FSRS)
          ▲                                                         │
          └──────────────  Progress: recurring errors, focus  ◄─────┘
```

Every interaction should either teach something immediately (an explanation suited to the user's level) or feed a card the user will review later.

Non-goals: public sign-up, native mobile apps, speech/pronunciation (maybe later).

### Why a rewrite

v1's "LangGraph agents" did not use LangGraph. Grammar answers came from a hardcoded dictionary, vocabulary explanations were string templates, and phrasal verbs were a Python list. History lived in a Python list in memory (lost on restart). The torch/transformers/Java stack was heavy and could not explain *why* something is wrong. Nothing in the agent code carries over. The deployment approach (Docker Compose on `oci-server`, `/assistant/` over Tailscale) and the feature ideas do.

## 2. Constraints

| Constraint | Consequence |
|---|---|
| Local inference preferred | Ollama runs in the stack. Cloud is opt-in per user. |
| `oci-server`: OCI Ampere A1, 4 ARM Neoverse-N1 cores, 23 GB RAM (~18 GB free), no GPU, 29 GB free disk; `openclaw` stopped on 2026-11-12 | Only a small (~4B effective) model at Q4 fits. Measured: 7.7 tok/s with gemma4:e4b at 3 threads, so one request at a time, streaming, caching, and pre-generating static content. |
| Multiple users, Tailscale-only | Admin-created accounts, sessions, per-user settings and data. |
| Phone use | Responsive PWA; reviews work offline. |

Container images verified to publish arm64: `ollama/ollama`, `erikvl87/languagetool`, `postgres`.

Development: code is edited on the laptop and rsynced to `/opt/apps/english-assistant-v2` on `oci-server` (`make watch` + `make dev-up`), separate from v1's `/opt/apps/english-assistant`. Backend unit tests run locally on SQLite with a fake LLM; Postgres-specific behaviour is exercised on the server.

## 3. Architecture

```
Browser (Svelte PWA)
   │  /assistant/          static assets (nginx)
   │  /assistant/api/*     JSON + SSE
   ▼
web (nginx) ──► api (FastAPI, Python 3.12)
                  ├── db            Postgres 17
                  ├── ollama        local LLM (OpenAI-compatible /v1)
                  ├── languagetool  instant rule-based error detection
                  └── OpenRouter    optional cloud LLM (HTTPS)
```

Only `web` publishes a port. The `api`, `db`, `ollama` and `languagetool` containers are internal (v1 exposed 5432 and 8000 on the host).

RAM budget: ollama with gemma4:e4b ~7.2 GB (limit 10 GB), languagetool ~1.5 GB (`Java_Xmx=1g`), postgres ~0.5 GB, api ~0.3 GB.

### Tech stack

- **Backend:** FastAPI, SQLAlchemy 2 (async, psycopg 3), Alembic, Pydantic v2, `httpx`, `openai` SDK (pointed at Ollama or OpenRouter), `fsrs` (py-fsrs), `argon2-cffi`. Tooling: `uv`, `ruff`, `pytest`.
- **Frontend:** Svelte 5 + Vite + TypeScript, Tailwind 4, `vite-plugin-pwa`, `idb` (IndexedDB), `partial-json` (rendering JSON while it streams). Vite `base: '/assistant/'`.

## 4. LLM layer

One client, two profiles. Both Ollama and OpenRouter speak the OpenAI Chat Completions API:

```python
class LLMProfile:   # from settings
    name: Literal["local", "cloud"]
    base_url: str   # http://ollama:11434/v1  |  https://openrouter.ai/api/v1
    api_key: str    # "ollama"                |  ${OPENROUTER_API_KEY}
    model: str      # e.g. qwen3:4b           |  e.g. anthropic/claude-haiku-5.5
    max_concurrency: int  # 1 for local

class LLM:
    async def stream_json(task, messages, schema, *, user) -> AsyncIterator[Chunk]
    async def complete_json(task, messages, schema, *, user) -> dict
```

- **Routing.** A request asks for `mode = quick | deep`. `quick` uses local. `deep` uses cloud only if `user.cloud_allowed` and they are under `user.cloud_daily_limit`; otherwise it falls back to local and says so in the response.
- **Structured output.** Every task has a Pydantic schema passed as `response_format: json_schema`. The output is validated, with one retry that includes the validation error. For cloud, only models that support structured outputs on OpenRouter may be configured. Phase 0 checks that Ollama's `/v1` endpoint honours `json_schema` with the chosen model.
- **Concurrency.** An `asyncio.Semaphore` per profile. While a request waits, the SSE stream sends `{"type":"queued","position":n}` so the UI can show "waiting, 2 ahead".
- **Cache.** Key: `sha256(task, prompt_version, profile.model, normalized_input, cefr_level, explain_lang)`. Hits return instantly and are never charged to cloud quota.
- **Prompts.** Live in `backend/app/llm/prompts/<task>.md` with a `version:` header. Bumping the version invalidates that task's cache.
- **Accounting.** The `llm_calls` table records profile, model, task, tokens, latency, cost (from OpenRouter usage), and cache hits.
- **Model notes** (from [benchmarks/RESULTS.md](benchmarks/RESULTS.md)). Local model `gemma4:e4b`; every request sends `reasoning_effort: "none"` (thinking otherwise costs minutes per request). A Modelfile pins `num_thread 3` (configurable): on 4 cores, oversubscribing threads makes generation about 10× slower. `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_KEEP_ALIVE=-1` (cold load takes ~100 s; the API reloads the model if it is missing, see `app/llm/warmup.py`). Expect about 7 s to first token and about 28 s per correction.

## 5. Features

### 5.1 Write (correction)

1. **Instant (< 1 s):** LanguageTool `/v2/check` with `motherTongue=es`. Matches are underlined in the editor right away.
2. **LLM (streamed):** the input is the text, the LanguageTool matches as hints, false-friend hints (`app/write/false_friends.py`, matched against the text), and the user's level and language. Output schema (`app/write/schema.py`, the same shape benchmarked in phase 0):

```json
{
  "corrected": "string",
  "errors": [
    {"original": "string", "correction": "string",
     "category": "<taxonomy>", "explanation": "string (in explain_lang, at CEFR level)"}
  ],
  "overall_feedback": "string"
}
```

   `tip` and `natural_rewrite` were dropped: each output token costs about 0.13 s on the local CPU. They can return as deep-mode extras.
   The explanation language is checked with a stopword vote (`app/write/langcheck.py`); if it is wrong, the model gets one retry with feedback. An answer that still fails is shown but not cached.
3. The server computes a word-level diff with `difflib`; the LLM does not produce it.
4. Each error becomes a `mistakes` row. The user can turn any error into a cloze card with one click ("Practise this", from the result, the mistake log or History), or automatically with the `auto_cloze` setting. The cloze (`app/cards/cloze.py`) blanks the correction inside its sentence of the corrected text and shows what the student wrote: `_____ with you. (not: "I am agree")` → `I agree with you.` The done event carries `mistakes: [{id, card_id}]`, aligned with `errors`.

**Error taxonomy** (fixed, so statistics work): `article`, `preposition`, `verb_tense`, `verb_form`, `subject_verb_agreement`, `word_order`, `false_friend`, `collocation`, `word_choice`, `plural_countable`, `pronoun`, `spelling`, `punctuation`, `capitalization`, `register`, `other`.

### 5.2 Lookup (word or phrase, ES→EN or EN→ES)

```json
{
  "headword": "string", "direction": "en-es | es-en",
  "translations": ["string"], "part_of_speech": "string",
  "meanings": [{"definition": "string", "style": "neutral|formal|informal|slang"}],
  "examples": [{"en": "string", "es": "string"}],
  "collocations": ["string"],
  "false_friends": [{"word": "string", "note": "string"}],
  "notes": "string | null"
}
```

`style` is the register (`register` would shadow a Pydantic attribute). The direction is `auto` (the model decides), `en-es` or `es-en`; the result offers to redo it the other way. Known false friends (`lookup_false_friends`, matched on the English word or its Spanish lookalike) are passed as hints. "Add to deck" makes a vocab card with the English term on the front. The cache key uses the lowercased query, so repeated lookups are instant for every user at the same level and language. Measured with prompt v2: about 43 s (≈280 output tokens; a third of them are JSON keys), with translations visible after about 10 s while streaming.

### 5.3 Ask (grammar questions, comparisons)

Free-form question in, then `{answer_md, examples[], related_topics[], suggested_cards[{front, back}]}` out. The Markdown is rendered with `marked` and sanitized with DOMPurify. Suggested cards are added with one click (type `grammar`); related topics link to a new Ask. The language check ignores Markdown emphasis and code, where the English examples go. About 40 s per answer (≈240 output tokens). Pre-generated topics (5.5, phase 5) will be checked first, and the answer will link to them.

### 5.4 Review (spaced repetition)

- **Card types:** `vocab` (front/back), `cloze` (made from a mistake: "I'm agree" → "I ___ (agree)"), `phrasal_verb`, `grammar`.
- **Scheduling:** FSRS via `fsrs` (`app/reviews/scheduler.py`: desired retention 0.9, learning steps 1 and 10 min, fuzzing on), with ratings Again/Hard/Good/Easy. Card state is stored in columns (`due`, `stability`, `difficulty`, `state`, `step`, `reps`, `lapses`, `last_review`) so "due today" is just an indexed query. `/reviews/due` returns, for each card, the interval each rating would give (computed without fuzzing) for the button labels. Suspended cards are never due.
- **Sync:** every rating carries a client-generated `client_id` (unique per user) and its client timestamp. `POST /reviews/batch` sorts by timestamp and replays; ids already applied come back as `duplicate`, so retrying a batch is safe. Timestamps more than 5 min in the future are treated as now, and ones older than the card's last review are moved up to it (FSRS needs time to move forward). The server state is authoritative.
- **Session (phase 4):** the Review page rates one card at a time through a localStorage queue (one per user, since family members share devices) flushed after every answer, so a dropped connection loses nothing. Cards whose new due time is within 20 min (learning steps) come back in the same session. Keyboard: Space/Enter shows the answer, 1–4 rate.
- **Offline (phase 6):** the PWA downloads the due queue (plus the next 24 h, `until=`) into IndexedDB and uses the same batch endpoint.

### 5.5 Pre-generated content

Phrasal verbs (319, A2–C1), grammar topics (64), and words Spanish speakers confuse (61: 36 pairs such as *make/do* and *say/tell*, plus 25 false friends such as *actually ≠ actualmente*). Browsed in **Learn** (`/learn`) by kind and level, with search.

- **What to generate** is curated by hand in `backend/content/lists/*.tsv`: key, CEFR level, and for grammar the error categories the topic helps with (these link focus areas to topics). The model only fills in the details.
- **Shape.** Phrasal verbs are language-neutral: 1–3 meanings with a simple English definition, Spanish translation, pattern (`get over sth`), separable or not, and an example with its translation. Grammar topics and confusables are prose, so each has one variant per explanation language (`data.es`, `data.en`): summary, Markdown explanation (≤220 words), examples, common Spanish-speaker mistakes, and 3 practice cards (a sentence with a blank and a hint).
- **Checks** (one retry with feedback, as in Write): phrasal-verb examples must contain every particle (catches meanings of a different verb, e.g. *put up* for *put up with*; such meanings are dropped if a good one remains); practice fronts must have a blank; explanations must be in the variant's language.
- `python -m app.content.generate <kind> --profile cloud|local [--limit N] [--only key] [--level B1] [--force]` writes one file per item, `backend/content/<kind>/<key>.json`, with the model, profile, prompt version and date. Existing files are skipped, so a run can be resumed. The owner reviews (and may edit) the files in git.
- **Review.** Each file has `review.status`: `pending` when generated, `approved` once read and accepted, or `needs_human` when the assistant could not vouch for it (with notes on what to check). `python -m app.content.review status | show | set` lists, prints and marks items. The owner's decision (2026-11-19): the assistant reviews everything it can; anything it can't is marked `needs_human` and waits for a person.
- `python -m app.content.seed` upserts the **approved** files into `content_items` (by kind + key; `version` goes up when a file changes). The API runs it on every start, after the migrations, so a deploy with new files publishes them. Removing a file does not delete the row, because cards may point at it.
- **Add to deck:** a phrasal verb gives one card (front: the verb; back: translations and the first definition); a grammar topic or confusable gives its practice cards (type `grammar`). Cards keep `content_item_id`, and duplicates (same type and front) are not created. Progress for content comes from those cards, not from a separate status.
- **Links:** each focus area links to the closest-level grammar topic for its category (or a confusable for `false_friend`/`word_choice`). Ask searches the content as soon as a question is sent and shows matching pages while the model answers, and related topics link to a page when one matches.

The content was generated on 2026-11-26 with `google/gemini-3.1-flash-lite` (444 items, $0.46) and reviewed item by item; see RESULTS.md. Using cloud for this one-off batch job is recommended: it's a small one-time cost and the quality matters because everyone reuses the content. Generation runs in a separate process with its own queue, so with the local model users wait behind at most one item (Ollama serializes requests).

### 5.6 Progress

`GET /progress/summary?tz=` buckets days and weeks in the user's time zone (sent by the browser), in Python; per-user volumes are small.

- Mistakes per category per week (8 weeks), shown as a heatmap. **Focus:** the top 3 categories by `2 × last 14 days + previous 14 days` whose count is not decreasing (if all are decreasing, the most frequent anyway). Categories that at least halved are listed as "improving". Focus areas link to the filtered mistake log and to an Ask question; phase 5 will link them to grammar topics.
- Review streak (consecutive days with a review, still alive if the last one was yesterday), reviews per day for 30 days, cards due now and by the end of the day, cards learned (stability > 21 days), and words in the deck per week (vocab + phrasal-verb cards).
- Navigation (2026-11-27): the four core tools, Write, Lookup, Ask and Translate, are always one tap away (bottom bar on mobile, top bar on desktop). Everything for learning over time sits under **Improve** (Overview, Review, Learn, Deck, Progress, Mistakes, History), with its own sub-navigation. `/` opens the last tool used (Write for a new user). Each tool has its own icon and colour (Write indigo, Lookup emerald, Ask amber, Translate sky; `lib/tools.ts`). Keyboard: Alt+1…4 open the tools and focus their text box, Alt+5 opens Improve; Alt+Shift+number does the same for browsers that use Alt+number to switch tabs (Chrome and Firefox on Linux).
- Improve's Overview shows the due count, streak and focus areas above links to its sections.
- Translate: a sentence or short text (up to 1000 characters), Spanish → English or the other way, detected automatically. It returns a natural translation, up to 2 alternatives (more formal, more casual) and up to 3 notes in the explanation language on expressions that don't translate literally. A check retries when the translation comes back in the source language. Short translations can be added to the deck as vocabulary cards. Lookup suggests Translate for whole sentences, and Translate suggests Lookup for single words.

### 5.7 History

Every Write, Lookup and Ask is an `entries` row. History is searchable and filterable by kind, with cursor pagination on `id`. Search is Postgres full-text search on `to_tsvector('simple', input)` (GIN expression index `ix_entries_input_fts`; `simple` because inputs mix English and Spanish) OR'ed with `ILIKE` for partial words; SQLite (tests) uses `ILIKE` only. Accents are not folded (`libreria` doesn't find `librería`). Opening an entry shows its stored output with no LLM call; the Write diff and false-friend notes are recomputed. "Redo" opens the feature page with the same input. Deleting an entry deletes its mistakes; cards made from it stay (`ON DELETE SET NULL`).

### 5.8 Installable app and offline

- `vite-plugin-pwa` (`registerType: 'prompt'`): manifest, icons generated from `public/icon.svg` (`npx pwa-assets-generator`), and a service worker that precaches the app shell. API responses are never cached by the service worker. A new version shows a "Reload" prompt instead of reloading in the middle of a correction.
- Offline review: `/reviews/due?until=now+24h` is saved in IndexedDB (per user) every time Review loads; ratings go to an IndexedDB queue (atomic updates) and are sent as batches by the Review page and by a background sync (on login, on `online`, every 30 s). The last user is cached in localStorage so the app opens offline; logout clears the device data.
- **Requires a trusted certificate.** Browsers only register service workers on trusted HTTPS. The app's address is https://fran-english.duckdns.org/assistant/ (since 2026-11-26): a DuckDNS name pointing at the server's Tailscale IP (so only tailnet members can reach it), with a Let's Encrypt certificate obtained by DNS-01 through DuckDNS (`deployment/https-duckdns.sh`; no inbound port), renewed by the daily `acme-renew` systemd timer. The old Tailscale hostname still works but has a self-signed certificate, so install and offline don't work there.

## 6. Users and auth

- The first admin account is created with `python -m app.cli create-user --admin`. The admin page (`/admin`) then creates, edits and disables users (disabling ends their sessions), resets passwords (a generated one, shown once), sets `cloud_allowed` and `cloud_daily_limit`, and shows model usage (calls, cache hits, failures, latency and cost by day, user, task and model).
- Passwords are hashed with argon2id. Sessions use a random 32-byte token, stored hashed in `sessions`, in a cookie with `HttpOnly; Secure; SameSite=Lax; Path=/assistant/` and a 30-day sliding expiry.
- Requests that change data must carry the `X-Requested-With` header (CSRF defence on top of SameSite). Logins are rate-limited per username and IP.
- **Per-user settings:** `cefr_level` (A2–C1), `explain_lang` (`es` or `en`), default mode (`quick` or `deep`), and automatic cloze creation on/off.
- All queries are scoped by `user_id`. Shared tables (`content_items`, `llm_cache`) contain no user text beyond the normalized input.

## 7. Data model

```
users(id, username UNIQUE, password_hash, display_name, is_admin, is_active,
      cefr_level, explain_lang, default_mode, auto_cloze,
      cloud_allowed, cloud_daily_limit, created_at)
sessions(id, user_id FK, token_hash UNIQUE, expires_at, created_at, user_agent)
entries(id, user_id FK, kind[write|lookup|ask], input TEXT, output JSONB,
        profile, model, cached BOOL, created_at)
mistakes(id, user_id FK, entry_id FK, category, original, correction, explanation, created_at)
cards(id, user_id FK, type, front, back, extra JSONB,
      source_entry_id FK NULL, source_mistake_id FK NULL UNIQUE, content_item_id FK NULL,
      due, state, step, stability, difficulty, reps, lapses, last_review,   -- mirrors fsrs.Card
      suspended BOOL, created_at)
review_logs(id, card_id FK, user_id FK, client_id UNIQUE(user_id, client_id), rating, reviewed_at,
            duration_ms, state_before, elapsed_days, created_at)
content_items(id, kind, key UNIQUE(kind,key), level, title, categories JSONB, data JSONB, version, updated_at)
llm_cache(key PK, task, output JSONB, created_at, hits)
llm_calls(id, user_id FK NULL, task, profile, model, tokens_in, tokens_out,
          latency_ms, cost_usd, cache_hit, ok, created_at)
```

Indexes: `cards(user_id, due)`, `review_logs(user_id, reviewed_at)`, `mistakes(user_id, created_at)`, `entries(user_id, created_at)`, GIN on `to_tsvector('simple', entries.input)` (Postgres only). SQLite runs with `PRAGMA foreign_keys=ON` so cascades behave as in Postgres.

## 8. API (prefix `/assistant/api`)

| Method | Path | Notes |
|---|---|---|
| POST | `/auth/login`, `/auth/logout` · GET `/auth/me` | session cookie |
| PATCH | `/me/settings` | level, language, mode |
| POST | `/write` | SSE: `lt` → `queued` → `delta`… → `done` (final JSON, `diff`, `entry_id`) |
| POST | `/write/check` | LanguageTool only, for underlining while typing |
| GET | `/mistakes?category=&limit=` | mistake log: counts per category and recent items |
| POST | `/lookup`, `/ask` | SSE, same event shape |
| GET | `/entries?kind=&q=&cursor=&limit=` · GET/DELETE `/entries/{id}` | history; detail adds `extra` (Write: `diff`, `false_friends`, `mistakes`) |
| GET `/cards?type=&q=` · POST `/cards` · PATCH/DELETE `/cards/{id}` | cards | POST returns `{card, created}`; an existing card with the same type and front is returned instead of a duplicate |
| POST | `/cards/from-mistake/{mistake_id}` | cloze card, one per mistake |
| GET | `/reviews/due?until=&limit=` · POST `/reviews/batch` | due cards with interval previews; batch of `{client_id, card_id, rating, reviewed_at}` → `applied`, `duplicate`, `rejected`, new card states |
| GET | `/content/{kind}?level=&category=&q=` · GET `/content/{kind}/{key}` · POST `/content/{kind}/{key}/cards` · GET `/content/search?q=` | pre-generated content; detail picks the user's explanation language |
| GET | `/progress/summary?tz=` | focus areas, streak, charts |
| GET | `/health` | db, ollama, languagetool status |
| * | `/admin/users…` | admin only |

## 9. Repository layout (after cut-over)

```
backend/
  app/{main.py, config.py, db.py, auth/, llm/{client.py, prompts/}, features/{write,lookup,ask,cards,review,progress,content,history,admin}/}
  alembic/  tests/  pyproject.toml
frontend/
  src/{lib/{api.ts, sse.ts, offline/}, routes/…}  vite.config.ts  package.json
content/            reviewed pre-generated JSON (in git)
deployment/         docker-compose.yml, docker-compose.dev.yml, nginx.conf, Dockerfiles
docs/               DESIGN.md, TASKS.md, benchmarks/
```

The v1 directories (`backend/agents`, `backend/api`, `backend/utils`, `database/`, the loose test HTML and scripts, and `.kiro/`) are removed at cut-over.

## 10. Testing

- **Backend:** pytest against a real Postgres (testcontainers or a compose service), with a `FakeLLM` that returns fixture JSON. Schema contract tests make sure each prompt's sample output validates.
- **Prompt evaluation:** `docs/benchmarks/` holds a set of 30 sentences with errors typical of Spanish speakers and their expected categories. A small script reports category accuracy, JSON validity rate, and latency per model.
- **Frontend:** Vitest for the offline queue and FSRS sync logic, plus a Playwright smoke test (login → write → review).

## 11. Risks and open points

| Risk | Mitigation |
|---|---|
| Local latency too high for the Write feature | Measure in phase 0. Options: a smaller model, a shorter schema (explanations generated on demand per error), or making `deep` the default for allowed users. |
| Small model is poor at categorizing errors | Feed LanguageTool categories as hints. The benchmark set tracks this. |
| Ollama `/v1` ignores `json_schema` for some models | Fall back to Ollama's native `/api/chat` `format` field inside the same client. |
| Another CPU-heavy service on the host (e.g. `openclaw` restarted) | Thread count is configurable; drop to 2 threads. Measured: 4 threads under contention ran at 0.7 tok/s. |
| Offline review conflicts (same user on two devices) | Replay by timestamp; FSRS tolerates reordering well enough for personal use. |
