# English Assistant v2 — Tasks

See [DESIGN.md](DESIGN.md). Each phase ends with something deployable that runs alongside v1 (different port) until cut-over.

## Phase 0 — Model benchmark (decides the local model)

- [x] Build `docs/benchmarks/write_set.jsonl`: 30 sentences with typical Spanish-speaker errors and their expected categories
- [x] `docs/benchmarks/bench.py`: send the Write prompt to an OpenAI-compatible endpoint; record time to first token, tok/s, total time, JSON validity, category accuracy
- [x] Run Ollama temporarily on `oci-server` (internal only) and pull the candidates: `gemma4:e4b`, `qwen3.5:4b`, `gemma3:4b`, `granite4.2:3b` (updated list, 2026-11-12)
- [x] Check that `/v1` `response_format: json_schema` is honoured, per model (yes, all 4)
- [x] Run the benchmark with `openclaw` running (2 threads), then a thread sweep after stopping `openclaw`
- [ ] Run the same set against 1–2 OpenRouter models as a quality reference (blocked: no API key yet)
- [x] Write up results in `docs/benchmarks/RESULTS.md`; local model = `gemma4:e4b`, num_thread 3, thinking off (cloud default pending)

## Phase 1 — Skeleton, auth, LLM layer

- [x] Remove the v1 code (it stays in git history; v1 keeps running from its own server path)
- [x] `backend/`: uv project, FastAPI app factory, settings, async SQLAlchemy, Alembic baseline (`users`, `sessions`, `llm_cache`, `llm_calls`)
- [x] Auth: argon2 hashing, session cookie, login rate limit, CSRF header check, `create-user` CLI
- [x] LLM client: profiles, routing (quick/deep, quota), semaphore with queue position, cache, accounting, schema validation with retry
- [x] SSE helper with the event types `lt | queued | delta | done | error`
- [x] `/health` checking db, ollama and languagetool
- [x] `frontend/`: Svelte 5 + Vite + TS + Tailwind 4, `base=/assistant/`, login page, app shell, settings page
- [x] Compose v2: `web`, `api`, `db`, `ollama`, `languagetool`; only `web` publishes a port; memory/CPU limits
- [x] pytest setup (SQLite locally, `TEST_DATABASE_URL` for Postgres) with `FakeBackend`; ruff; Makefile targets
- [x] Rewrite `CLAUDE.md` for v2
- [x] Run v2 on oci-server next to v1 and verify login + `/admin/llm-test` end to end (2026-11-12: warm first token 1.5 s; cold model load ~100 s, so the model is kept loaded and preloaded by ollama-init)
- [x] Install `rsync` on oci-server (2026-11-13)
- [x] Host nginx: `location /assistant/` → 127.0.0.1:8090; v2 bound to loopback with secure cookies (2026-11-13)

## Phase 2 — Write and the mistake log

- [x] LanguageTool client (`motherTongue=es`) and instant underline in the editor (`/write/check`, debounced while typing)
- [x] Write prompt and schema, error taxonomy enum, server-side diff
- [x] `entries` and `mistakes` tables; persist on `done` (`entries.tsv` full-text search moves to phase 3 with History)
- [x] UI: editor, streamed rendering (`partial-json`), diff view, error cards, mistake log page
- [x] "Make cloze" button on error cards: done in phase 3 ("Practise this")
- [x] Benchmark the production prompt (`python -m app.write.bench`, see RESULTS.md): 83% exact, recall 0.75, explanations 100% Spanish, ~33 s
- [x] False-friend hints in the prompt (41 entries). gemma4 still misses #5/#7 even with hints, so the result also shows fixed false-friend notes from the list. Retest with the cloud model.
- [x] Validate the explanation language and retry once if it drifts (stopword vote; failed answers are not cached)

## Phase 3 — Lookup, Ask, cards, history

- [x] Lookup prompt and schema; UI with "Add to deck" (direction auto/en-es/es-en, false-friend hints, ~43 s)
- [x] Ask prompt and schema; markdown rendering (marked + DOMPurify); suggested cards (~40 s)
- [x] `cards` table (FSRS columns ready for phase 4) and CRUD; Deck page; cloze from mistakes, one click or automatic (`auto_cloze`)
- [x] History: list, full-text search (GIN expression index), open stored output, redo, delete
- [ ] Accent-insensitive search (`unaccent`), if it turns out to matter
- [ ] Lookup/Ask latency: ~40% of output tokens are JSON keys; try shorter keys or a cloud default if it feels slow

## Phase 4 — Review and progress

- [x] FSRS scheduling with `fsrs`; `review_logs`
- [x] `/reviews/due`, `/reviews/batch` (timestamp-ordered replay)
- [x] Review UI (keyboard and touch), with the four ratings
- [x] Progress: focus categories, streak, mistakes-per-category chart, vocabulary growth
- [x] Home dashboard: due count, focus areas, quick actions (moved to Improve → Overview on 2026-11-27)
- [ ] Daily limit on new cards, if auto-cloze makes sessions too long
- [ ] Offline "Hard"/"Good" on a new card does not bring it back in the same session (no schedule until sync); would need FSRS in the browser

## Phase 5 — Pre-generated content

- [x] Curated lists: 319 phrasal verbs, 64 grammar topics (with error categories), 61 confusables and false friends (`backend/content/lists/`)
- [x] `app.content.generate` for phrasal verbs, grammar topics and confusables (local or cloud, resumable, checks with one retry)
- [x] `app.content.seed`, run on every API start; migration 0005 (`content_items`, `cards.content_item_id`)
- [x] Learn UI: browse by kind and level, search, item pages, add to deck; focus areas and Ask link to topics
- [x] Sample generated with the local model (3 phrasal verbs, 2 grammar topics, 2 confusables) to tune the prompts
- [x] Review workflow: `review.status` in each file, `app.content.review` CLI, seed publishes only approved items
- [x] Cloud model chosen by benchmark: `google/gemini-3.1-flash-lite` (RESULTS.md, 2026-11-26)
- [x] Full generation with the cloud model: 444 items, $0.46, prompts v3 (practice cards with exactly one answer)
- [x] Every item reviewed against `backend/content/REVIEW.md` (8 parallel reviewers plus spot checks): 442 approved, most with small fixes; deployed
- [ ] Owner: decide the 2 `needs_human` pages (`argument-argumento`, `especially-specially`; see `python -m app.content.review status`)

## Phase 6 — PWA, admin, cut-over

- [x] `vite-plugin-pwa`: manifest, icons, service worker (app shell), update prompt; IndexedDB due cards (next 24 h) and rating queue; offline review and sync (tested on localhost with the network cut)
- [x] Trusted TLS certificate: https://fran-english.duckdns.org/assistant/ (DuckDNS → Tailscale IP, Let's Encrypt via DNS-01, `deployment/https-duckdns.sh`, renewal by the `acme-renew` systemd timer); service worker verified (2026-11-26)
- [x] Admin UI (`/admin`): users (create, edit, disable, reset password), cloud permission and limit, model usage
- [x] Playwright smoke test (login → write → practise → review): `make smoke`, against the deployed app with a throwaway user
- [x] Cut-over on `oci-server` (2026-11-27): v1 containers, volumes (3), images and `/opt/apps/english-assistant` removed after a backup to `~/backups/` (v1's database had no tables); freed ~4.9 GB
- [x] Merge `v2` → `main` (fast-forward, local; push to GitHub pending the owner's OK)

## After phase 6 (2026-11-27)

- [x] Translate: sentences and short texts, es ⇄ en, history, cards (migration 0006 widens `entries.kind`)
- [x] Navigation: core tools (Write, Lookup, Ask, Translate) + Improve hub; `/` opens the last tool
