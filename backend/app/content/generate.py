"""Generate pre-generated content files with a model (DESIGN.md §5.5).

    python -m app.content.generate grammar --profile cloud
    python -m app.content.generate phrasal_verb --profile local --limit 5 --out /tmp/content

Writes content/<kind>/<key>.json; existing files are skipped unless --force. The owner reviews the
files in git, then `python -m app.content.seed` (run on every API start) loads them.
"""

import argparse
import asyncio
import json
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.config import get_settings
from app.content.build import (
    PER_LANGUAGE,
    SCHEMAS,
    build_messages,
    clean,
    item_file,
    make_check,
    prompt_version,
    task_name,
)
from app.content.lists import CONTENT_DIR, Topic, load_topics
from app.db import Database
from app.llm.client import Done, Failed, LLMService, Retrying, profiles_from_settings
from app.models import ContentKind, Mode


@dataclass
class SystemUser:
    """Stands in for a user in LLMService: no quota, no user id in the accounting."""

    default_mode: str
    id: int | None = None
    cloud_allowed: bool = True
    cloud_daily_limit: int = 1_000_000


@dataclass
class Generated:
    data: dict
    model: str
    retried: bool


async def generate_one(llm: LLMService, topic: Topic, lang: str | None, mode: Mode) -> Generated | str:
    """One model answer that passed its checks, or why it failed."""
    retried = False
    async for ev in llm.stream_json(
        task=task_name(topic.kind),
        prompt_version=prompt_version(topic.kind),
        messages=build_messages(topic, lang),
        schema=SCHEMAS[topic.kind],
        cache_input={"key": topic.key, "level": topic.level, "lang": lang},
        user=SystemUser(mode.value),  # type: ignore[arg-type]
        mode=mode,
        check=make_check(topic, lang),
    ):
        if isinstance(ev, Retrying):
            retried = True
        elif isinstance(ev, Failed):
            return ev.message
        elif isinstance(ev, Done):
            if make_check(topic, lang)(ev.data):
                return "still failing its checks after a retry"
            if ev.fallback_reason:
                return f"wanted the cloud model but got local ({ev.fallback_reason})"
            return Generated(clean(topic.kind, ev.data, topic), ev.model, retried)
    return "no answer"


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()
    mode = Mode.deep if args.profile == "cloud" else Mode.quick
    profiles = profiles_from_settings(settings)
    if args.profile == "cloud" and "cloud" not in profiles:
        print("The cloud profile is not configured (CLOUD_LLM_API_KEY and CLOUD_LLM_MODEL).", file=sys.stderr)
        return 2
    db = Database(settings.database_url)
    llm = LLMService(profiles, db.sessions)
    kind = ContentKind(args.kind)
    topics = load_topics(kind)
    if args.only:
        topics = [t for t in topics if t.key in set(args.only)]
    if args.level:
        topics = [t for t in topics if t.level in set(args.level)]
    out_dir = Path(args.out) / kind.value
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [t for t in topics if args.force or not (out_dir / f"{t.key}.json").exists()][: args.limit or None]
    langs = args.langs.split(",") if kind in PER_LANGUAGE else [None]
    print(f"{kind.value}: {len(todo)} to generate ({len(topics) - len(todo)} done or filtered out), langs={langs}")
    failed = 0
    done = 0
    sem = asyncio.Semaphore(args.jobs)

    async def one(topic: Topic) -> None:
        nonlocal failed, done
        async with sem:
            started = time.monotonic()
            data, model, problem, retries = {}, None, None, 0
            for lang in langs:
                res = await generate_one(llm, topic, lang, mode)
                if isinstance(res, str):
                    problem = f"{lang or ''} {res}".strip()
                    break
                model = res.model
                retries += res.retried
                if lang:
                    data[lang] = res.data
                else:
                    data = res.data
            took = time.monotonic() - started
            done += 1
            if problem:
                failed += 1
                print(f"[{done}/{len(todo)}] {topic.key}: FAILED ({problem}) {took:.0f}s", flush=True)
                return
            generated = {
                "model": model,
                "profile": args.profile,
                "prompt_version": prompt_version(kind),
                "date": datetime.now(UTC).date().isoformat(),
            }
            path = out_dir / f"{topic.key}.json"
            path.write_text(json.dumps(item_file(topic, data, generated), ensure_ascii=False, indent=2) + "\n")
            retry_note = f" ({retries} retry)" if retries else ""
            print(f"[{done}/{len(todo)}] {topic.key}: ok {took:.0f}s{retry_note}", flush=True)

    try:
        await asyncio.gather(*(one(t) for t in todo))
    finally:
        await db.dispose()
    return 1 if failed else 0


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m app.content.generate", description=__doc__.split("\n\n")[0])
    p.add_argument("kind", choices=[k.value for k in ContentKind])
    p.add_argument("--profile", choices=["local", "cloud"], default="cloud")
    p.add_argument("--out", default=str(CONTENT_DIR), help="content directory (default: backend/content)")
    p.add_argument("--langs", default="es,en", help="explanation languages for grammar and confusables")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--level", action="append", help="only this CEFR level (repeatable)")
    p.add_argument("--only", action="append", help="only this key (repeatable)")
    p.add_argument("--force", action="store_true", help="regenerate files that already exist")
    p.add_argument("--jobs", type=int, default=0, help="items in parallel (default: 1 local, 4 cloud)")
    args = p.parse_args()
    args.jobs = args.jobs or (4 if args.profile == "cloud" else 1)
    sys.exit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
