"""Translate task: output schema. The translation comes first so it streams in before the notes."""

from pydantic import BaseModel

from app.lookup.schema import Direction


class Alternative(BaseModel):
    text: str
    note: str  # when to use it (more formal, more casual…)


class TranslateOut(BaseModel):
    direction: Direction
    translation: str
    alternatives: list[Alternative]
    notes: list[str]
