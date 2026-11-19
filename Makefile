# English Assistant v2
include /opt/PERSONAL/scripts/Makefile.deploy   # sync, watch, deploy, dev-up, dev-down

# ROS (or other) PYTHONPATH entries leak pytest plugins into the venv; keep them out.
PY   := cd backend && env -u PYTHONPATH uv run
NODE := cd frontend && fnm exec --using 22

.PHONY: install test lint fmt check build web-dev migration logs smoke

install:
	cd backend && uv sync
	$(NODE) npm ci

test:
	$(PY) pytest -q

lint:
	$(PY) ruff check .
	$(PY) ruff format --check .
	$(NODE) npm run -s check

fmt:
	$(PY) ruff check --fix .
	$(PY) ruff format .

check: lint test

build:
	$(NODE) npm run -s build

# Vite dev server locally, API on the server (needs WEB_BIND=<tailscale ip> on the server).
web-dev:
	$(NODE) env VITE_API_TARGET=http://frankyclaw-server.tailef14cf.ts.net:8090 npm run dev

# make migration m="add cards table"
migration:
	$(PY) env DATABASE_URL=sqlite+aiosqlite:////tmp/ea-autogen.db alembic upgrade head
	$(PY) env DATABASE_URL=sqlite+aiosqlite:////tmp/ea-autogen.db alembic revision --autogenerate -m "$(m)"
	rm -f /tmp/ea-autogen.db

logs:
	@bash -c 'source .deploy && ssh $$REMOTE_HOST "cd $$REMOTE_PATH && docker compose -f $$COMPOSE_FILE logs -f --tail=100 api"'

# Browser smoke test against the deployed app (real model, ~1 min); needs `npx playwright install chromium` once.
smoke:
	bash deployment/smoke.sh
