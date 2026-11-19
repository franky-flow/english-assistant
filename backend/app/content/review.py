"""Review generated content before it is published (DESIGN.md §5.5).

    python -m app.content.review status                       # counts, and items flagged for a human
    python -m app.content.review show grammar so-such         # one item as readable text
    python -m app.content.review set grammar so-such --status approved --by fran
    python -m app.content.review set grammar so-such --status needs_human --note "Rule 2 looks wrong"

Statuses: pending (generated, not reviewed), approved (published by app.content.seed), needs_human
(reviewed by the assistant but not trusted: a person must check it before it is published).
"""

import argparse
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.content.lists import CONTENT_DIR
from app.models import ContentKind

STATUSES = ("pending", "approved", "needs_human")


def path_for(base: Path, kind: str, key: str) -> Path:
    return base / kind / f"{key}.json"


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, item: dict[str, Any]) -> None:
    path.write_text(json.dumps(item, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def set_review(item: dict[str, Any], status: str, by: str, notes: list[str]) -> dict[str, Any]:
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}")
    review: dict[str, Any] = {"status": status, "by": by, "date": datetime.now(UTC).date().isoformat()}
    if notes:
        review["notes"] = notes
    return {**item, "review": review}


def all_items(base: Path) -> list[tuple[Path, dict[str, Any]]]:
    return [(p, load(p)) for kind in ContentKind for p in sorted((base / kind.value).glob("*.json"))]


def render(item: dict[str, Any]) -> str:
    """Plain text of every field a learner will see, for reading in a terminal."""
    out = [f"{item['kind']}/{item['key']}  [{item['level']}]  {item['title']}", f"review: {item.get('review')}"]
    d = item["data"]
    if item["kind"] == ContentKind.phrasal_verb:
        out.append(f"spanish: {', '.join(d['spanish'])}   formal: {d['formal']}")
        for m in d["meanings"]:
            sep = "separable" if m["separable"] else "not separable"
            out += [
                f"- {m['definition']} = {m['spanish']}  ({m['pattern']}, {sep})",
                f"    {m['example']} / {m['example_es']}",
            ]
        if d.get("note_es"):
            out.append(f"note: {d['note_es']}")
        return "\n".join(out)
    for lang, v in d.items():
        out += [f"\n== {lang}: {v['summary']}", v["explanation_md"]]
        out += [
            f"  ex: {e.get('word', '') + ': ' if e.get('word') else ''}{e['en']} / {e['es']}" for e in v["examples"]
        ]
        out += [f"  mistake: {m['wrong']} -> {m['right']}  ({m['why']})" for m in v["common_mistakes"]]
        out += [f"  card: {p['front']} -> {p['back']}" for p in v["practice"]]
    return "\n".join(out)


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m app.content.review", description=__doc__.split("\n\n")[0])
    p.add_argument("--dir", default=str(CONTENT_DIR))
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sh = sub.add_parser("show")
    sh.add_argument("kind", choices=[k.value for k in ContentKind])
    sh.add_argument("keys", nargs="+")
    st = sub.add_parser("set")
    st.add_argument("kind", choices=[k.value for k in ContentKind])
    st.add_argument("keys", nargs="+")
    st.add_argument("--status", required=True, choices=STATUSES)
    st.add_argument("--by", required=True, help="who reviewed it, e.g. fran or claude")
    st.add_argument("--note", action="append", default=[])
    args = p.parse_args()
    base = Path(args.dir)

    if args.cmd == "status":
        items = all_items(base)
        counts = Counter((i["kind"], i.get("review", {}).get("status", "pending")) for _, i in items)
        for kind in ContentKind:
            row = "  ".join(f"{s} {counts[(kind.value, s)]}" for s in STATUSES)
            print(f"{kind.value:13} {row}")
        flagged = [i for _, i in items if i.get("review", {}).get("status") == "needs_human"]
        if flagged:
            print("\nNeeds a human:")
            for i in flagged:
                print(f"  {i['kind']}/{i['key']}: {'; '.join(i['review'].get('notes', []))}")
        return
    for key in args.keys:
        path = path_for(base, args.kind, key)
        if not path.exists():
            sys.exit(f"{path} not found")
        if args.cmd == "show":
            print(render(load(path)) + "\n")
        else:
            save(path, set_review(load(path), args.status, args.by, args.note))
            print(f"{args.kind}/{key}: {args.status}")


if __name__ == "__main__":
    main()
