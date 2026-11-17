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
- [x] Home dashboard: due count, focus areas, quick actions
- [ ] Daily limit on new cards, if auto-cloze makes sessions too long
- [ ] Offline "Hard"/"Good" on a new card does not bring it back in the same session (no schedule until sync); fine for phase 4, revisit with the IndexedDB queue

## Phase 5 — Pre-generated content

- [ ] `app.content.generate` for phrasal verbs, grammar topics and confusables
- [ ] Generate (cloud profile), owner reviews `content/` in git, then `app.content.seed`
- [ ] Browse UI by level; add to deck; Ask links to topics

## Phase 6 — PWA, admin, cut-over

- [ ] `vite-plugin-pwa`: manifest, icons, service worker; IndexedDB due queue; offline review queue and sync
- [ ] Admin UI: users, cloud permission and limit, `llm_calls` usage view
- [ ] Playwright smoke test (login → write → review)
- [ ] Cut-over on `oci-server`: stop v1, point `/assistant/` at v2, remove v1 volumes after confirmation
- [ ] Merge `v2` → `main`
