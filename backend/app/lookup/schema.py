"""Lookup (dictionary) task: output schema. Lists are kept short in the prompt; each token costs ~0.13 s locally."""

from enum import StrEnum

from pydantic import BaseModel


class Direction(StrEnum):
    en_es = "en-es"
    es_en = "es-en"


class Style(StrEnum):
    neutral = "neutral"
    formal = "formal"
    informal = "informal"
    slang = "slang"


class Meaning(BaseModel):
    definition: str
    style: Style  # register (formal, informal…); "register" would shadow a BaseModel attribute


class Example(BaseModel):
    en: str
    es: str


class FalseFriendNote(BaseModel):
    word: str
    note: str


class LookupOut(BaseModel):
    headword: str
    direction: Direction
    translations: list[str]
    part_of_speech: str
    meanings: list[Meaning]
    examples: list[Example]
    collocations: list[str]
    false_friends: list[FalseFriendNote]
    notes: str | None
