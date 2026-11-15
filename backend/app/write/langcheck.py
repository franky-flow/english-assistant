"""Cheap check that explanations are in the language the user asked for.

gemma4:e4b followed the explanation-language instruction 91% of the time in the benchmark. A
stopword vote is enough to catch the misses (English-only explanations for a Spanish setting).
"""

import re

_WORD = re.compile(r"[a-záéíóúñü]+", re.I)
_QUOTED = re.compile(r"[\"“'‘][^\"”'’]*[\"”'’]")

STOPWORDS = {
    "es": {
        "el",
        "la",
        "los",
        "las",
        "un",
        "una",
        "de",
        "del",
        "que",
        "en",
        "y",
        "se",
        "por",
        "para",
        "con",
        "es",
        "no",
        "lo",
        "como",
        "pero",
        "su",
        "al",
        "más",
        "usamos",
        "decimos",
        "correcto",
        "debe",
        "verbo",
        "palabra",
        "frase",
        "español",
        "inglés",
        "significa",
    },
    "en": {
        "the",
        "an",
        "of",
        "to",
        "in",
        "and",
        "is",
        "it",
        "that",
        "for",
        "with",
        "this",
        "be",
        "are",
        "you",
        "not",
        "should",
        "use",
        "means",
        "word",
        "verb",
        "sentence",
        "instead",
    },
}


def detect(text: str) -> str | None:
    """'es', 'en', or None if there isn't enough signal. Quoted examples are ignored."""
    words = [w.lower() for w in _WORD.findall(_QUOTED.sub(" ", text))]
    scores = {lang: sum(w in sw for w in words) for lang, sw in STOPWORDS.items()}
    best = max(scores, key=lambda k: scores[k])
    other = min(scores, key=lambda k: scores[k])
    if scores[best] < 3 or scores[best] < 2 * scores[other]:
        return None
    return best


def wrong_language(texts: list[str], expected: str) -> str | None:
    """Return the detected language if it clearly isn't `expected`, else None."""
    lang = detect(" ".join(texts))
    return lang if lang and lang != expected else None
