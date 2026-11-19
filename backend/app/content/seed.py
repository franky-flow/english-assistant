"""Load the reviewed content files into `content_items` (upsert by kind + key). Runs on every API start.

    python -m app.content.seed [--dir backend/content]

Items whose file is removed are kept (cards may point at them); edit or delete them in the database if needed.
"""

import argparse
import asyncio
import json
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.content.lists import CONTENT_DIR
from app.db import Database, utcnow
from app.models import ContentItem, ContentKind

log = logging.getLogger("app.content.seed")


def read_files(base: Path) -> list[dict]:
    items = []
    for kind in ContentKind:
        for path in sorted((base / kind.value).glob("*.json")):
            item = json.loads(path.read_text(encoding="utf-8"))
            if item.get("kind") != kind.value or item.get("key") != path.stem:
                raise ValueError(f"{path}: kind/key do not match the file location")
            items.append(item)
    return items


def _fields(item: dict) -> dict:
    data = dict(item["data"])
    for extra in ("words", "spanish"):  # list metadata the API needs alongside the generated data
        if extra in item:
            data[f"_{extra}"] = item[extra]
    return {"level": item["level"], "title": item["title"], "categories": item.get("categories", []), "data": data}


async def seed(s: AsyncSession, base: Path = CONTENT_DIR) -> tuple[int, int]:
    """Returns (created, updated). Unchanged items are not touched."""
    created = updated = 0
    existing = {(c.kind, c.key): c for c in (await s.scalars(select(ContentItem))).all()}
    for item in read_files(base):
        if item.get("review", {}).get("status") != "approved":
            continue  # pending or flagged for human review: not published (an existing row is left as it is)
        fields = _fields(item)
        row = existing.get((item["kind"], item["key"]))
        if row is None:
            s.add(ContentItem(kind=item["kind"], key=item["key"], version=1, updated_at=utcnow(), **fields))
            created += 1
        elif any(getattr(row, k) != v for k, v in fields.items()):
            for k, v in fields.items():
                setattr(row, k, v)
            row.version += 1
            row.updated_at = utcnow()
            updated += 1
    await s.commit()
    return created, updated


async def run(base: Path) -> None:
    db = Database(get_settings().database_url)
    try:
        async with db.sessions() as s:
            created, updated = await seed(s, base)
        print(f"content: {created} created, {updated} updated")
    finally:
        await db.dispose()


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m app.content.seed")
    p.add_argument("--dir", default=str(CONTENT_DIR))
    asyncio.run(run(Path(p.parse_args().dir)))


if __name__ == "__main__":
    main()
