"""Build the Write messages: system prompt from llm/prompts/write.md, user turn with the text and hints."""

from app.languagetool import LTMatch
from app.llm import prompts
from app.write.false_friends import FalseFriend, hint_lines
from app.write.schema import ErrorCategory

LANG_NAMES = {"es": "Spanish", "en": "English"}
MAX_LT_HINTS = 12


def prompt_version() -> str:
    return prompts.load("write")[0]


def system_prompt(level: str, explain_lang: str) -> str:
    _, tpl = prompts.load("write")
    return tpl.substitute(
        level=level,
        lang_name=LANG_NAMES[explain_lang],
        categories=", ".join(c.value for c in ErrorCategory),
    )


def lt_hint_lines(text: str, matches: list[LTMatch]) -> list[str]:
    lines = []
    for m in matches[:MAX_LT_HINTS]:
        fragment = text[m.offset : m.offset + m.length]
        fix = f' → "{m.replacements[0]}"' if m.replacements else ""
        lines.append(f'"{fragment}"{fix}: {m.message}')
    return lines


def user_message(text: str, lt_matches: list[LTMatch], false_friends: list[FalseFriend]) -> str:
    parts = [f"Student's text:\n<<<\n{text}\n>>>"]
    if lt := lt_hint_lines(text, lt_matches):
        parts.append("Grammar checker notes:\n" + "\n".join(f"- {line}" for line in lt))
    if ff := hint_lines(false_friends):
        parts.append("Possible false friends:\n" + "\n".join(f"- {line}" for line in ff))
    return "\n\n".join(parts)


def build_messages(
    text: str, level: str, explain_lang: str, lt_matches: list[LTMatch], false_friends: list[FalseFriend]
) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": system_prompt(level, explain_lang)},
        {"role": "user", "content": user_message(text, lt_matches, false_friends)},
    ]
