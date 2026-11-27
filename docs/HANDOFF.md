# Handoff: state and pending decisions (2026-11-27)

Read this first in a new session, then `CLAUDE.md`, `docs/TASKS.md` and `docs/DESIGN.md`. Visual summary of phases 0–4 and the model evaluation: `docs/reports/summary-2026-11-18.html`.

## Where things stand

- **Cut-over done (2026-11-27):** v1 removed from the server (backup in `~/backups/`), `main` fast-forwarded to `v2` locally; pushing to GitHub awaits the owner's OK.
- **Branch `v2`.** Phases 0–5 are done. Phase 6 is done except the cut-over, which the owner said to leave for now. Everything is deployed. 88 backend tests pass (`make check`), and `make smoke` (a browser test against production) passes.
- **Live:** https://frankyclaw-server.tailef14cf.ts.net/assistant/ (oci-server, over Tailscale). Only user: `fran` (admin).
- **Models:** quick = local `gemma4:e4b`; deep = cloud `google/gemini-3.1-flash-lite` via OpenRouter (configured 2026-11-26, reasoning off; ~$0.0004 and ~1.6 s per correction). Choice and benchmark: RESULTS.md, "Cloud model".
- **Phase 6 delivered:**
  - Admin page (`/admin`): users and model usage.
  - Installable app with offline review. It is tested, but it **needs a trusted certificate** before it works on real devices; see decision B.
  - Smoke test (`make smoke`).
- **Content:** 444 items generated with the cloud model ($0.46) and reviewed against `backend/content/REVIEW.md`: 442 approved and published, 2 `needs_human` (`argument-argumento`, `especially-specially`).

## Owner decisions already made (2026-11-19)

1. Content with the cloud model.
2. The assistant reviews all it can; items it can't vouch for are marked for human review.
3. Go ahead with phase 6. The cut-over (stopping v1, deleting its volumes, merging to `main`) is on hold, together with the small open items and server maintenance.

## Waiting on the owner

### A. Two content pages to decide

`python -m app.content.review status` lists them with the reviewer's notes. Either rewrite and approve them (`review set ... --status approved --by fran`), or leave them unpublished.
- **argument-argumento:** Spanish "argumento" also means a line of reasoning, so only the "plot" sense is a false friend.
- **especially-specially:** dictionaries accept *especially* in the purpose sense ("made especially for you").

**OpenRouter budget (done 2026-11-26):** the app has its own key with a $5 **lifetime** limit (no monthly reset), plus a per-user daily cap in the app (20 cloud calls, set in `/admin`). The key's usage and remaining credit are at openrouter.ai → Settings → API Keys. When the credit runs out, deep mode falls back to the local model (the reason shows in the UI); raise the limit there.

### B. HTTPS: done (2026-11-26)

- The app is at **https://fran-english.duckdns.org/assistant/**, with a Let's Encrypt certificate (valid until 2027-02-24).
- It renews automatically through the `acme-renew` systemd timer; the server has no cron.
- The name resolves to the Tailscale IP, so it only works inside the tailnet.
- The old Tailscale hostname still works but has a self-signed certificate, so it can't install the app or run it offline. Optional: redirect it to the new address (a change to the existing `openclaw` nginx site, which needs approval).
- To check renewal: `systemctl list-timers acme-renew.timer`, and `sudo /root/.acme.sh/acme.sh --list --home /root/.acme.sh`.

### C. Later (owner said to ignore for now)

- Small open items in TASKS.md: daily limit on new cards, accent-insensitive search, Lookup/Ask latency.
- Server maintenance: apt backlog and a pending reboot, as of 2026-11-13.
- **Jetson Orin Nano 8 GB** (the owner's idea, to consider): run the model at home, on the Jetson's GPU, instead of on the server's CPU.

## Working notes for the next session

- **Python:**
  - Always run Python as `env -u PYTHONPATH uv run ...`; ROS on `PYTHONPATH` breaks pytest.
  - Migrations: `make migration m="..."`, then rename the file to `000N_...` and set `revision = "000N"`.
- **Frontend:** Node 22 runs only through `fnm exec --using 22`. The repo has **no Prettier config**, so don't run `npx prettier` on existing files: its defaults reformat everything.
- **Smoke test:** `make smoke` (needs `npx playwright install chromium` once, in `frontend/`). The service worker can be tested on `http://localhost` through `ssh -N -L 18090:127.0.0.1:8090 oci-server`; localhost counts as a secure origin.
- **Deploy:** `make sync`, then `ssh oci-server "cd /opt/apps/english-assistant-v2 && docker compose -f deployment/compose.yml up -d --build api web"`. The API runs migrations and the content seed on start.
- **Generating content on the server** without restarting the API:

  ```sh
  mkdir -p /tmp/ea-out && chmod 777 /tmp/ea-out
  docker compose -f deployment/compose.yml run --rm --no-deps -T -v /tmp/ea-out:/out api \
    python -m app.content.generate grammar --profile cloud --out /out
  ```

  Copy the files back with `scp` into `backend/content/`. The files are owned by uid 10001, so remove them from inside a container.
- **Killing processes:** don't use `pkill -f <pattern>` from the Bash tool; the pattern matches the tool's own shell and kills it. Use `pgrep -f "[s]sh -N ..."` and then `kill`.
- **Browser tests:**
  - Create a temporary user with `docker compose exec -T -e EA_PASSWORD=... api python -m app.cli create-user <name>`, and delete it afterwards with SQL (the delete cascades).
  - Playwright can't open `file://` URLs; serve files over local HTTP instead.
  - Screenshots go under `.playwright-mcp/`.
