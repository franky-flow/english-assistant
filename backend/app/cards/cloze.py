"""Turn a Write mistake into a cloze card: the corrected sentence with the fix blanked out."""

import re
from dataclasses import dataclass

BLANK = "_____"
_SENTENCE_END = re.compile(r"[.!?]+(?:\s+|$)")


@dataclass(frozen=True)
class Cloze:
    front: str
    back: str


def sentence_around(text: str, start: int, end: int) -> tuple[int, int]:
    """Bounds of the sentence in `text` that contains text[start:end]."""
    s = 0
    for m in _SENTENCE_END.finditer(text):
        if m.end() <= start:
            s = m.end()
        elif m.start() >= end:
            return s, m.end()
    return s, len(text)


def make_cloze(original: str, correction: str, corrected_text: str) -> Cloze:
    """Front: corrected sentence with the correction blanked, plus what the student wrote. Back: the sentence.

    Falls back to a plain "correct this" card when the correction can't be found in the corrected text
    (or is empty, i.e. the fix was a deletion).
    """
    fix = correction.strip()
    wrong = original.strip()
    i = corrected_text.lower().find(fix.lower()) if fix else -1
    if i < 0:
        return Cloze(front=f"Correct this: “{wrong}”", back=fix or f"(remove “{wrong}”)")
    j = i + len(fix)
    s, e = sentence_around(corrected_text, i, j)
    sentence = corrected_text[s:e].strip()
    blanked = (corrected_text[s:i] + BLANK + corrected_text[j:e]).strip()
    return Cloze(front=f"{blanked}\n(not: “{wrong}”)", back=sentence)
