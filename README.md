# English Assistant

A self-hosted English tutor for Spanish speakers. It corrects your writing and explains each mistake at your level, looks up words and phrases, answers grammar questions, and turns all of it into spaced-repetition cards.

It runs a local LLM (Ollama, `gemma4:e4b`) on a 4-core ARM server with no GPU. An OpenRouter-compatible cloud model can optionally be enabled per user for "deep" answers.

- Stack: FastAPI · SQLAlchemy/Alembic · Postgres · Ollama · LanguageTool · Svelte 5 + Vite + Tailwind 4 (PWA)
- Design and roadmap: [docs/DESIGN.md](docs/DESIGN.md), [docs/TASKS.md](docs/TASKS.md)
- Why this model and these settings: [docs/benchmarks/RESULTS.md](docs/benchmarks/RESULTS.md)

## Quick start (server)

```bash
cp deployment/.env.example deployment/.env    # set POSTGRES_PASSWORD (openssl rand -base64 32)
docker compose -f deployment/compose.yml up -d --build
docker compose -f deployment/compose.yml exec api python -m app.cli create-user you --admin
```

The first start downloads the model (~6.6 GB). Health: `GET /assistant/api/health`.

## Development

See [CLAUDE.md](CLAUDE.md) for commands and conventions. In short: `make install`, `make check`, `make watch` + `make dev-up` to run on the server with hot reload.
