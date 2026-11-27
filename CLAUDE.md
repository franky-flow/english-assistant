# CLAUDE.md

English Assistant v2: a self-hosted English tutor for Spanish speakers (the owner plus family and friends), built around a learning loop: Write/Lookup/Ask/Translate → mistakes and cards → spaced-repetition Review → Progress.

- Design: `docs/DESIGN.md`. Task list by phase: `docs/TASKS.md`. Local model benchmark: `docs/benchmarks/RESULTS.md`.
- v2 is the only version: `main` = `v2` since the cut-over on 2026-11-27, when v1 was removed from the server (backup in `~/backups/` on oci-server; its database had no tables). The app is at https://fran-english.duckdns.org/assistant/.

## Commands

```bash
make install     # uv sync (backend) + npm ci (frontend, Node 22 via fnm)
make check       # ruff + svelte-check + pytest
make test        # backend tests only (SQLite + FakeLLM, no services needed)
make fmt
make build       # frontend production build
make migration m="describe change"   # autogenerate an Alembic revision
make sync | watch | dev-up | dev-down | deploy | logs   # server workflow (see .deploy)
make smoke       # Playwright login → write → review against the deployed app (throwaway user)
```

Single test: `cd backend && env -u PYTHONPATH uv run pytest tests/test_llm.py -k cache -q`

Always run Python through `env -u PYTHONPATH`: the shell has ROS Jazzy on `PYTHONPATH`, and its pytest plugin breaks the venv. Node 22 is only available through `fnm exec --using 22` (the system Node is 18).

## Layout

- `backend/app/`: FastAPI. `main.py` is the app factory (`create_app(settings, llm_backend)`); all routes sit under `/assistant/api`.
  - `auth/`: argon2 passwords, session cookie (`ea_session`, hashed in the DB, 30-day sliding expiry), login rate limit, `deps.py` (`DB`, `CurrentUser`, `AdminUser`).
  - `llm/client.py`: `LLMService.stream_json(...)` is the only way to call a model. It handles routing (quick = local Ollama, deep = cloud via OpenRouter if allowed and under quota), the FIFO `Gate` with queue position, strict JSON-schema output with one retry, the cache (`llm_cache`) and accounting (`llm_calls`).
  - `entries.py`: `stream_task(...)` runs one LLM task as SSE and saves the answer as an `entries` row (History); Write, Lookup, Ask and Translate all use it. `on_save` adds rows in the same transaction (Write: mistakes, auto-cloze cards).
  - `write/`, `lookup/`, `ask/`, `translate/`: one folder per feature (schema, prompt building, routes). Prompts are `llm/prompts/<task>.md`; bump `version:` when you change one (it is part of the cache key).
  - `cards/`: CRUD and `cloze.py` (mistake → cloze card). `history/`: list, search, detail, delete.
  - `content/`: pre-generated content. `lists.py` reads the curated `backend/content/lists/*.tsv`; `build.py` (prompts, checks, file format); `generate.py` and `seed.py` CLIs (seed runs on every API start); `routes.py` (browse, search, add to deck, focus-area topic links). Generated files: `backend/content/<kind>/<key>.json`, reviewed in git.
  - `reviews/`: FSRS (`scheduler.py` maps `cards` columns ↔ `fsrs.Card`), `/reviews/due`, `/reviews/batch` (idempotent by `client_id`). `progress/`: `/progress/summary` (streak, focus areas, weekly charts in the user's `tz`).
  - `sse.py`: maps LLM events to the SSE event names `lt | queued | delta | retry | done | error`. Routes use `response_class=EventSourceResponse` and `yield`.
  - `csrf.py`: every non-GET request under the API prefix must carry `X-Requested-With`.
  - `admin/`: `/admin/users` (accounts) and `/admin/usage` (model calls), admin only. `cli.py`: `python -m app.cli create-user|set-password|list-users`.
- `backend/alembic/`: migrations. They must work on both Postgres (prod) and SQLite (tests), so use `app.db.JSONType` and `as_utc()`.
- `frontend/src/`: Svelte 5 (runes) + Vite + Tailwind 4, base `/assistant/`. `lib/api.ts` (fetch + types), `lib/sse.ts` (POST SSE parser), `lib/task.svelte.ts` (`StreamTask`: queue/stream/done state for one LLM request), result views reused by History (`WriteResultView`, `LookupView`, `AskView`), `lib/reviews.ts` (rating queue and the next 24 h of due cards in IndexedDB, flushed as batches; offline review), `lib/pwa.svelte.ts` (service worker update prompt, online state), `lib/progress.ts`, `lib/Columns.svelte` (one-hue column chart), `lib/session.svelte.ts`, `lib/router.svelte.ts` (tiny history router), `routes/*.svelte`.
- `deployment/`: `compose.yml` (db, api, web, ollama, ollama-init, languagetool), `compose.dev.yml`, `ollama-init.sh`, `.env.example`.

## Rules that matter

- Local LLM requests must send `reasoning_effort: "none"` (the `LOCAL_LLM_EXTRA` default), and the Ollama model must pin `num_thread` (3 by default). Without either, requests take minutes. See RESULTS.md.
- One local request at a time (`local_llm_concurrency=1`). Design UIs around a ~7 s first token and ~25–30 s total, with streaming and queue position.
- Every user-scoped query filters by `user_id`. Users can't change `is_admin`, `cloud_allowed` or `cloud_daily_limit` through `/me/settings` (there's a test for this).
- Only the `web` container publishes a port (127.0.0.1:8090 in prod). The host nginx on oci-server terminates TLS; changing it requires the owner's approval.
- Tests use `FakeBackend` (tests/conftest.py) and never call a real model.
