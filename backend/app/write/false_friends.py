"""Spanish→English false friends, used as hints for the Write prompt.

In the phase 0 benchmark no local model caught "actually" (= currently) or "library" (= bookshop)
on its own. When one of these words appears in the student's text, the prompt gets a short note
and the model decides whether the student used it with the Spanish meaning.
"""

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class FalseFriend:
    word: str  # English headword shown in the hint
    forms: str  # regex alternation of inflected forms
    means: str  # what the English word really means (in Spanish)
    trap: str  # the Spanish lookalike learners confuse it with
    instead: str  # English word(s) for the Spanish meaning


FALSE_FRIENDS: list[FalseFriend] = [
    FalseFriend("actually", "actually", "en realidad, de hecho", "actualmente", "currently, nowadays, at the moment"),
    FalseFriend("library", "library|libraries", "biblioteca", "librería", "bookshop, bookstore"),
    FalseFriend("embarrassed", "embarrassed", "avergonzado", "embarazada", "pregnant"),
    FalseFriend("assist", "assist|assists|assisted|assisting", "ayudar", "asistir (a un evento)", "attend"),
    FalseFriend(
        "attend",
        "attend|attends|attended|attending",
        "asistir a",
        "atender (a alguien)",
        "serve, deal with, look after",
    ),
    FalseFriend(
        "realize", "reali[sz]e|reali[sz]es|reali[sz]ed|reali[sz]ing", "darse cuenta", "realizar", "carry out, do, make"
    ),
    FalseFriend("sensible", "sensible", "sensato", "sensible", "sensitive"),
    FalseFriend("career", "career|careers", "trayectoria profesional", "carrera (universitaria)", "degree, studies"),
    FalseFriend("success", "success|successes", "éxito", "suceso", "event, incident"),
    FalseFriend("exit", "exit|exits", "salida", "éxito", "success"),
    FalseFriend("constipated", "constipated", "estreñido", "constipado", "have a cold"),
    FalseFriend(
        "molest", "molest|molests|molested|molesting", "abusar sexualmente", "molestar", "bother, annoy, disturb"
    ),
    FalseFriend("carpet", "carpet|carpets", "alfombra", "carpeta", "folder"),
    FalseFriend("argument", "argument|arguments", "discusión, razonamiento", "argumento (de una película)", "plot"),
    FalseFriend("eventually", "eventually", "finalmente, al final", "eventualmente", "possibly, occasionally"),
    FalseFriend("fabric", "fabric|fabrics", "tela", "fábrica", "factory"),
    FalseFriend("record", "record|records|recorded|recording", "grabar, registro", "recordar", "remember, remind"),
    FalseFriend("parents", "parents", "padres", "parientes", "relatives"),
    FalseFriend("casualty", "casualty|casualties", "víctima", "casualidad", "coincidence, chance"),
    FalseFriend(
        "compromise",
        "compromise|compromises|compromised",
        "acuerdo mutuo, ceder",
        "compromiso",
        "commitment, engagement",
    ),
    FalseFriend("deception", "deception", "engaño", "decepción", "disappointment"),
    FalseFriend(
        "introduce",
        "introduce|introduces|introduced|introducing",
        "presentar (a alguien)",
        "introducir",
        "insert, put in",
    ),
    FalseFriend("lecture", "lecture|lectures", "conferencia, clase magistral", "lectura", "reading"),
    FalseFriend("large", "large", "grande", "largo", "long"),
    FalseFriend("notice", "notice|notices", "aviso, darse cuenta", "noticia", "news"),
    FalseFriend("preservative", "preservatives?", "conservante", "preservativo", "condom"),
    FalseFriend("pretend", "pretend|pretends|pretended|pretending", "fingir", "pretender", "intend, aim, try"),
    FalseFriend("resume", "resume|resumes|resumed", "reanudar", "resumir", "summarize, sum up"),
    FalseFriend("sympathetic", "sympathetic", "comprensivo, compasivo", "simpático", "nice, friendly"),
    FalseFriend("advise", "advise|advises|advised|advising", "aconsejar", "avisar", "warn, let know, tell"),
    FalseFriend("billion", "billion|billions", "mil millones", "billón", "trillion"),
    FalseFriend("costume", "costume|costumes", "disfraz", "costumbre", "custom, habit"),
    FalseFriend("dormitory", "dormitory|dormitories", "residencia de estudiantes", "dormitorio", "bedroom"),
    FalseFriend("educated", "educated", "culto, con estudios", "educado", "polite, well-mannered"),
    FalseFriend(
        "ignore", "ignore|ignores|ignored|ignoring", "no hacer caso", "ignorar (no saber)", "not know, be unaware of"
    ),
    FalseFriend("rope", "rope|ropes", "cuerda", "ropa", "clothes"),
    FalseFriend("support", "support|supports|supported", "apoyar", "soportar", "stand, put up with"),
    FalseFriend("agenda", "agenda|agendas", "orden del día", "agenda", "diary, planner"),
    FalseFriend("injury", "injury|injuries", "lesión", "injuria", "insult"),
    FalseFriend("mayor", "mayor|mayors", "alcalde", "mayor", "older, main, bigger"),
    FalseFriend("discuss", "discuss|discusses|discussed|discussing", "hablar de, tratar", "discutir (pelear)", "argue"),
]

_PATTERNS = [(ff, re.compile(rf"\b(?:{ff.forms})\b", re.I)) for ff in FALSE_FRIENDS]


def find_false_friends(text: str) -> list[FalseFriend]:
    return [ff for ff, pat in _PATTERNS if pat.search(text)]


def hint_lines(found: list[FalseFriend]) -> list[str]:
    return [
        f'"{ff.word}" means "{ff.means}" in English. If the student meant "{ff.trap}", the English is: {ff.instead}.'
        for ff in found
    ]


def _fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn").strip()


_TRAPS = [(ff, _fold(re.sub(r"\(.*?\)", "", ff.trap))) for ff in FALSE_FRIENDS]


def lookup_false_friends(term: str) -> list[FalseFriend]:
    """False friends relevant to a looked-up term: the English word itself, or its Spanish lookalike."""
    folded = _fold(term)
    by_trap = [ff for ff, trap in _TRAPS if trap == folded]
    by_word = [ff for ff, pat in _PATTERNS if pat.fullmatch(term.strip())]
    return list(dict.fromkeys(by_word + by_trap))
