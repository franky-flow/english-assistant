"""Prompt messages, output checks and the on-disk file format for pre-generated content."""

import re
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from app.cards.cloze import BLANK
from app.content.lists import Topic
from app.content.schema import ConfusableOut, GrammarOut, PhrasalVerbOut
from app.llm import prompts
from app.models import ContentKind
from app.write.langcheck import LANG_NAMES, wrong_language

SCHEMAS: dict[ContentKind, type[BaseModel]] = {
    ContentKind.phrasal_verb: PhrasalVerbOut,
    ContentKind.grammar: GrammarOut,
    ContentKind.confusable: ConfusableOut,
}
# Phrasal verbs are language-neutral (English definitions + Spanish translations); the others have prose.
PER_LANGUAGE = {ContentKind.grammar, ContentKind.confusable}

_BLANKS = re.compile(r"_{3,}")


def task_name(kind: ContentKind) -> str:
    return f"content_{kind.value}"


def prompt_version(kind: ContentKind) -> str:
    return prompts.load(task_name(kind))[0]


def build_messages(topic: Topic, lang: str | None) -> list[dict[str, str]]:
    _, tpl = prompts.load(task_name(topic.kind))
    system = tpl.substitute(level=topic.level, lang_name=LANG_NAMES[lang or "es"])
    if topic.kind == ContentKind.phrasal_verb:
        user = f"Phrasal verb: <<<{topic.title}>>>"
    elif topic.kind == ContentKind.grammar:
        user = f"Grammar topic: <<<{topic.title}>>>"
    elif topic.spanish:
        user = (
            f'English word: <<<{topic.words[0]}>>>\nIt is a false friend of the Spanish word "{topic.spanish}": '
            f'explain what "{topic.words[0]}" really means, and which English word to use for "{topic.spanish}".'
        )
    else:
        user = "Words: <<<" + ", ".join(topic.words) + ">>>"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def make_check(topic: Topic, lang: str | None) -> Callable[[dict[str, Any]], str | None]:
    """Feedback for one retry, or None if the answer is fine."""

    def check(d: dict[str, Any]) -> str | None:
        problems = []
        if topic.kind == ContentKind.phrasal_verb:
            missing = [m["example"] for m in d["meanings"] if not uses_particles(topic.title, m["example"])]
            if len(missing) == len(d["meanings"]):  # clean() drops the bad meanings; none left is a failure
                example = f' This one does not: "{missing[0]}".' if missing else ""
                problems.append(f'Every example must use the whole phrasal verb "{topic.title}".{example}')
        else:
            if no_blank := [p["front"] for p in d["practice"] if not _BLANKS.search(p["front"])]:
                problems.append(
                    f'Every practice front needs a blank written as ___; this one has none: "{no_blank[0]}".'
                )
            texts = [d["summary"], d["explanation_md"], *(m["why"] for m in d["common_mistakes"])]
            if lang and (got := wrong_language(texts, lang)):
                problems.append(
                    f"The explanations are in {LANG_NAMES[got]}, but they must be in {LANG_NAMES[lang]} "
                    "(English examples stay in English)."
                )
        if not problems:
            return None
        return " ".join(problems) + " Answer again with the corrected JSON."

    return check


def uses_particles(verb: str, sentence: str) -> bool:
    """All the words after the verb ("up", "with") appear: catches meanings of a different phrasal verb."""
    words = set(re.findall(r"[a-z']+", sentence.lower()))
    return all(p in words for p in verb.lower().split()[1:])


def clean(kind: ContentKind, d: dict[str, Any], topic: Topic | None = None) -> dict[str, Any]:
    if kind == ContentKind.phrasal_verb:
        if topic is None:
            return d
        return {**d, "meanings": [m for m in d["meanings"] if uses_particles(topic.title, m["example"])]}
    mistakes = [
        {**m, "wrong": plain(m["wrong"]), "right": plain(m["right"])}
        for m in d["common_mistakes"]
        if plain(m["wrong"]).lower() != plain(m["right"]).lower()  # no-op "mistakes" happen with small models
    ]
    return {
        **d,
        "examples": [{k: plain(v) for k, v in e.items()} for e in d["examples"]],
        "common_mistakes": mistakes,
        "practice": [{"front": _BLANKS.sub(BLANK, plain(p["front"])), "back": plain(p["back"])} for p in d["practice"]],
    }


_EMPHASIS = re.compile(r"\*\*?([^*]+)\*\*?")


def plain(s: str) -> str:
    """Plain-text fields sometimes come wrapped in Markdown emphasis; the UI shows them as text."""
    return _EMPHASIS.sub(r"\1", s).strip()


def item_file(topic: Topic, data: dict[str, Any], generated: dict[str, Any]) -> dict[str, Any]:
    """The JSON written to content/<kind>/<key>.json, reviewed in git and loaded by app.content.seed."""
    return {
        "kind": topic.kind.value,
        "key": topic.key,
        "level": topic.level,
        "title": topic.title,
        "categories": topic.categories,
        **({"words": topic.words} if topic.words else {}),
        **({"spanish": topic.spanish} if topic.spanish else {}),
        "generated": generated,
        "review": {"status": "pending"},  # set by app.content.review; only "approved" items are published
        "data": data,
    }
