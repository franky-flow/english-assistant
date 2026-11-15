"""Word-level diff between the student's text and the correction. Computed here, not by the LLM."""

import re
from difflib import SequenceMatcher

# Words (with internal apostrophes), runs of whitespace, or single punctuation marks.
_TOKEN = re.compile(r"\w+(?:['’]\w+)*|\s+|[^\w\s]")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text)


def word_diff(original: str, corrected: str) -> list[dict[str, str]]:
    """Ops covering both texts in order: {"op": equal|delete|insert|replace, "a": ..., "b": ...}."""
    a, b = tokenize(original), tokenize(corrected)
    ops: list[dict[str, str]] = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        ops.append({"op": tag, "a": "".join(a[i1:i2]), "b": "".join(b[j1:j2])})
    return ops
