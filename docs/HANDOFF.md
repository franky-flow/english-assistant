# Handoff: state and pending decisions (2026-11-19)

Read this first in a new session, then `CLAUDE.md`, `docs/TASKS.md` and `docs/DESIGN.md`. Visual summary of phases 0–4 and the model evaluation: `docs/reports/summary-2026-11-18.html`.

## Where things stand

- **Branch `v2`.** Phases 0–5 are done. Phase 6 is done except the cut-over, which the owner said to leave for now. Everything is deployed. 88 backend tests pass (`make check`), and `make smoke` (a browser test against production) passes.
- **Live:** https://frankyclaw-server.tailef14cf.ts.net/assistant/ (oci-server, over Tailscale). Only user: `fran` (admin).
- **Model:** local `gemma4:e4b`. Cloud (OpenRouter) is wired in but **not configured**: no key.
- **Phase 6 delivered:**
  - Admin page (`/admin`): users and model usage.
  - Installable app with offline review. It is tested, but it **needs a trusted certificate** before it works on real devices; see decision B.
  - Smoke test (`make smoke`).
- **Content:**
  - Owner's decision (2026-11-19): generate it with the cloud model.
  - Review rule: the assistant reviews everything it can and marks the rest `needs_human`. Only `approved` items are published (`python -m app.content.review status`).
  - Live today: 5 approved items.

## Owner decisions already made (2026-11-19)

1. Content with the cloud model.
2. The assistant reviews all it can; items it can't vouch for are marked for human review.
3. Go ahead with phase 6. The cut-over (stopping v1, deleting its volumes, merging to `main`) is on hold, together with the small open items and server maintenance.

## Waiting on the owner

### A. Cloud key (blocks the content)

- Create an OpenRouter key.
- On oci-server, set `CLOUD_LLM_API_KEY` and `CLOUD_LLM_MODEL` in `/opt/apps/english-assistant-v2/deployment/.env`, then `docker compose -f deployment/compose.yml up -d api`. Never paste the key into a chat.
- Then the assistant will:
  1. Benchmark 1–2 candidate models with `bench.py`.
  2. Generate everything (`--profile cloud`).
  3. Review each item: approve it, or mark it `needs_human` with notes.
  4. Commit and deploy.

### B. Trusted TLS certificate (blocks installing the app and offline use)

- The host nginx serves a **self-signed** certificate (CN frankyclaw-server.tailef14cf.ts.net, valid until 2036). Browsers refuse to register a service worker on it, so the app can't be installed or used offline.
- Proposal, which needs approval because it changes the host nginx:
  1. In the Tailscale admin console, enable **HTTPS certificates** (and MagicDNS, if it's off).
  2. On oci-server, run `sudo tailscale cert --cert-file /etc/ssl/tailscale/frankyclaw.crt --key-file /etc/ssl/tailscale/frankyclaw.key frankyclaw-server.tailef14cf.ts.net`.
  3. Point `ssl_certificate` and `ssl_certificate_key` in `/etc/nginx/sites-available/openclaw` at those files (back up the file first), then `nginx -t && systemctl reload nginx`.
  4. Add a monthly renewal (a systemd timer running `tailscale cert`, then an nginx reload). The certificates last 90 days.

### C. Later (owner said to ignore for now)

- Cut-over: stop v1, delete its volumes (irreversible), merge `v2` → `main`. `/assistant/` already points to v2.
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
