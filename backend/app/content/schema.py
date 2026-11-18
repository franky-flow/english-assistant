"""Model output schemas for pre-generated content (DESIGN.md §5.5)."""

from pydantic import BaseModel


class Example(BaseModel):
    en: str
    es: str


class Mistake(BaseModel):
    wrong: str
    right: str
    why: str


class Practice(BaseModel):
    front: str  # an English sentence with a blank ___ and a hint in brackets
    back: str  # the full correct sentence


class PhrasalMeaning(BaseModel):
    definition: str  # simple English
    spanish: str
    pattern: str  # e.g. "get over sth"
    separable: bool
    example: str
    example_es: str


class PhrasalVerbOut(BaseModel):
    """Language-neutral: definitions in simple English, translations in Spanish (all users are Spanish speakers)."""

    spanish: list[str]
    meanings: list[PhrasalMeaning]
    formal: str | None
    note_es: str | None


class GrammarOut(BaseModel):
    """One explanation language; a grammar item stores one per language."""

    summary: str
    explanation_md: str
    examples: list[Example]
    common_mistakes: list[Mistake]
    practice: list[Practice]


class ConfusableExample(BaseModel):
    word: str
    en: str
    es: str


class ConfusableOut(BaseModel):
    summary: str
    explanation_md: str
    examples: list[ConfusableExample]
    common_mistakes: list[Mistake]
    practice: list[Practice]
