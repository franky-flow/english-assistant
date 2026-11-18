"""The curated topic lists (content/lists/*.tsv): what to generate. The model fills in the details."""

from dataclasses import dataclass, field
from pathlib import Path

from app.models import CEFR, ContentKind

CONTENT_DIR = Path(__file__).resolve().parents[2] / "content"


@dataclass(frozen=True)
class Topic:
    kind: ContentKind
    key: str
    level: str
    title: str
    categories: list[str] = field(default_factory=list)
    words: list[str] = field(default_factory=list)  # confusables: English words; the Spanish one in `spanish`
    spanish: str | None = None  # false friends: the Spanish lookalike


def slug(s: str) -> str:
    return "-".join(s.lower().split())


def _rows(name: str, base: Path) -> list[list[str]]:
    lines = (base / "lists" / name).read_text(encoding="utf-8").splitlines()
    return [ln.split("\t") for ln in lines if ln.strip() and not ln.startswith("#")]


def load_topics(kind: ContentKind, base: Path = CONTENT_DIR) -> list[Topic]:
    out: list[Topic] = []
    if kind == ContentKind.phrasal_verb:
        for verb, level in _rows("phrasal_verbs.tsv", base):
            out.append(Topic(kind, slug(verb), CEFR(level), verb, ["collocation"]))
    elif kind == ContentKind.grammar:
        for key, level, cats, title in _rows("grammar.tsv", base):
            out.append(Topic(kind, key, CEFR(level), title, [c for c in cats.split(",") if c]))
    else:
        for key, level, words, typ in _rows("confusables.tsv", base):
            parts = words.split("|")
            spanish = next((p[3:] for p in parts if p.startswith("es:")), None)
            english = [p for p in parts if not p.startswith("es:")]
            if typ == "false_friend":
                title, cats = f"{english[0]} ≠ {spanish}", ["false_friend"]
            else:
                title, cats = " / ".join(english), ["word_choice"]
            out.append(Topic(kind, key, CEFR(level), title, cats, english, spanish))
    keys = [t.key for t in out]
    if len(keys) != len(set(keys)):
        raise ValueError(f"duplicate keys in the {kind} list")
    return out
