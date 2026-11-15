"""Prompt templates: `<task>.md` files with a `version: N` header, then `---`, then a string.Template body.

Bumping the version changes the cache key, so cached answers from the old prompt are not reused.
"""

from functools import cache
from pathlib import Path
from string import Template

_DIR = Path(__file__).parent


@cache
def load(task: str) -> tuple[str, Template]:
    raw = (_DIR / f"{task}.md").read_text(encoding="utf-8")
    header, _, body = raw.partition("\n---\n")
    if not header.startswith("version:") or not body:
        raise ValueError(f"prompt {task}.md needs a 'version: N' header and a '---' separator")
    return header.split(":", 1)[1].strip(), Template(body.strip())
