# Handoff: state and pending decisions (2026-11-18)

Read this first in a new session, then `CLAUDE.md`, `docs/TASKS.md` and `docs/DESIGN.md`. Visual summary of phases 0–4 and the model evaluation: `docs/reports/summary-2026-11-18.html`.

## Where things stand

- **Branch `v2`**, last commit `5f9d3e2`. Phases 0–5 are done, deployed and committed. 81 backend tests pass (`make check`).
- **Live:** https://frankyclaw-server.tailef14cf.ts.net/assistant/ (oci-server, over Tailscale). Only user: `fran` (admin, B1, explanations in Spanish, cloud allowed).
- **Model:** local `gemma4:e4b` (Ollama, 3 threads, thinking off, one request at a time). Cloud (OpenRouter) is wired in but **not configured**: no key, so "deep" mode silently falls back to local.

| Phase | What it delivered |
|---|---|
| 0 | Local model benchmark (30 sentences, 4 models): gemma4:e4b chosen; threads and "thinking" settings found by measurement |
| 1 | Auth (multi-user, sessions), per-user settings, LLM layer (queue, cache, retry, accounting), Compose deployment |
| 2 | Write: LanguageTool underlines while typing, streamed correction, error categories, mistake log, fixed false-friend notes |
| 3 | Lookup, Ask, cards (My deck), History with search, cloze cards from mistakes |
| 4 | Review with FSRS (offline-safe rating queue, background sync), Progress (streak, focus areas, charts), Home dashboard |
| 5 | Pre-generated content pipeline (lists, generator, checks, seed on start), Learn pages, links from focus areas and Ask; 5 reviewed starter items live |

Key findings (details in `docs/benchmarks/RESULTS.md`):
- Write: 83% exact match, 100% explanations in the right language, ~33 s per correction (first text ~10 s).
- Lookup ~43 s, Ask ~40 s.
- No local model catches false friends in Write, so the app shows fixed notes from a curated list.
- Content on the local model: phrasal verbs are good; about half of the grammar and confusable pages had an error a learner would absorb (correct English presented as a mistake, rules stated backwards, practice cards with two valid answers).

## Decisions you need to make

### 1. How to generate the full content (blocks finishing phase 5)

319 phrasal verbs, 64 grammar topics, 61 confusables. Only 5 items exist today.

| Option | Time | Quality | Cost |
|---|---|---|---|
| **A. Cloud (recommended)** | minutes | expected much better for grammar and confusables; not measured yet | small, one-off |
| B. Local, overnight | ~8.5 h; users wait behind one item at a time | phrasal verbs fine; grammar and confusables need line-by-line review | none |
| C. Mixed | phrasal verbs locally (~3.3 h) now, the rest with cloud later | best use of each | small |

For A or C you need to:
- Create an OpenRouter key and pick a model (I'd benchmark 1–2 candidates first with `bench.py`, the same 30 sentences used for the local model).
- Put `CLOUD_LLM_API_KEY` and `CLOUD_LLM_MODEL` in `/opt/apps/english-assistant-v2/deployment/.env` on the server yourself. Never paste the key into the chat.
- Decide whether family users get "deep" mode (`cloud_allowed`) and the daily limit (`cloud_daily_limit`, default 20).

### 2. Who reviews the content, and how strictly

Generated files land in `backend/content/<kind>/<key>.json`; nothing is published until it's committed and deployed. Choose one:
- **You review everything** in git before it's deployed (the current design). About 440 items; grammar and confusables take the longest.
- **I pre-screen.** I read every item, fix or drop the bad ones, and you spot-check. This is faster, but my judgement replaces yours on every item.
- **Publish phrasal verbs after a spot check, review grammar and confusables fully.** This matches the observed error rates.

### 3. Phase 6 scope and order

- **PWA:** installable app, offline review with an IndexedDB queue. Do you want it on phones now, or is the web app enough?
- **Admin UI:** create users, cloud permission and limits, usage view. Today this is done with the CLI (`python -m app.cli create-user ...`).
- **Accounts:** when to create accounts for family and friends, and with which level and language. That can happen before phase 6.

### 4. Cut-over from v1 (needs your explicit confirmation; destructive)

- `/assistant/` **already points to v2** (host nginx, since 2026-11-13). v1 is only reachable on port 8080, from `/opt/apps/english-assistant`.
- Remaining steps:
  1. Stop v1.
  2. Delete its volumes. This is irreversible; I'd list them for you first.
  3. Merge `v2` → `main`.
- Optional: the host nginx still has dead routes, `/` (openclaw, stopped) and `/english/` (nothing listening). Removing them needs your approval.

### 5. Small open items (decide if and when)

- A daily limit on new cards, in case automatic cards from mistakes make sessions too long.
- Accent-insensitive search (`libreria` should find `librería`).
- Faster Lookup and Ask: shorter JSON keys, or cloud by default.
- Offline: Hard or Good on a new card doesn't bring it back in the same session (fix with the IndexedDB queue in phase 6).

### 6. Server maintenance (yours to run)

As of 2026-11-13, oci-server had about 61 package updates pending (Docker, containerd, Tailscale) and a reboot into a newer kernel. Check whether that's still pending. Run Tailscale upgrades detached (`systemd-run`), because they drop the SSH session.

## Working notes for the next session

- **Python:**
  - Always run Python as `env -u PYTHONPATH uv run ...`; ROS on `PYTHONPATH` breaks pytest.
  - Migrations: `make migration m="..."`, then rename the file to `000N_...` and set `revision = "000N"`.
- **Frontend:** Node 22 runs only through `fnm exec --using 22`. The repo has **no Prettier config**, so don't run `npx prettier` on existing files: its defaults reformat everything.
- **Deploy:** `make sync`, then `ssh oci-server "cd /opt/apps/english-assistant-v2 && docker compose -f deployment/compose.yml up -d --build api web"`. The API runs migrations and the content seed on start.
- **Generating content on the server** without restarting the API:

  ```sh
  mkdir -p /tmp/ea-out && chmod 777 /tmp/ea-out
  docker compose -f deployment/compose.yml run --rm --no-deps -T -v /tmp/ea-out:/out api \
    python -m app.content.generate grammar --profile cloud --out /out
  ```

  Copy the files back with `scp` into `backend/content/`. The files are owned by uid 10001, so remove them from inside a container.
- **Browser tests:**
  - Create a temporary user with `docker compose exec -T -e EA_PASSWORD=... api python -m app.cli create-user <name>`, and delete it afterwards with SQL (the delete cascades).
  - Playwright can't open `file://` URLs; serve files over local HTTP instead.
  - Screenshots go under `.playwright-mcp/`.
