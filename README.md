# English Assistant

A self-hosted English tutor for Spanish speakers: first a quick assistant for everyday doubts, then a way to learn from them over time.

## What it does

**Core tools, one tap away:**

| | |
|---|---|
| **Write** | Paste a text and get it corrected, with each mistake explained at your level (in Spanish or English) and a word-by-word diff. Any mistake becomes a practice card. |
| **Lookup** | A dictionary for one word or expression, English ⇄ Spanish: translations, definitions, examples, common combinations and false-friend warnings (*librería* is *bookshop*, not *library*). |
| **Ask** | A teacher for grammar and usage questions (*since or for?*, *¿cuándo uso el present perfect?*): a short explanation, examples, practice cards and links to related lessons. |
| **Translate** | Sentences and short texts, mainly Spanish → English but also the other way: a natural translation, alternatives (more formal, more casual) and notes on expressions that don't translate literally. |

**Improve, for learning over time:**

- **Review**: spaced repetition (FSRS) of the cards you collect; works offline in the installed app.
- **Learn**: 444 reviewed lessons, ready to read: grammar topics, phrasal verbs, and confusing words and false friends.
- **Progress**: streak, your recurring mistakes (focus areas, with a lesson for each) and vocabulary growth.
- **Deck, Mistakes, History**: your cards, every mistake by category, and every answer, searchable and reopened instantly.

Everything is multi-user (family and friends), installable as an app on the phone, and each answer streams in as the model writes it.

## How it runs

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
