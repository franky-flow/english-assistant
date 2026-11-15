"""Write (correction) task: error taxonomy and the model's output schema.

The schema matches the one benchmarked in docs/benchmarks/bench.py. Extra fields (tips, a natural
rewrite) were left out on purpose: every output token costs ~0.13 s on the local CPU.
"""

from enum import StrEnum

from pydantic import BaseModel, Field


class ErrorCategory(StrEnum):
    # Fixed list so per-category statistics stay comparable over time (DESIGN.md §5.1).
    article = "article"
    preposition = "preposition"
    verb_tense = "verb_tense"
    verb_form = "verb_form"
    subject_verb_agreement = "subject_verb_agreement"
    word_order = "word_order"
    false_friend = "false_friend"
    collocation = "collocation"
    word_choice = "word_choice"
    plural_countable = "plural_countable"
    pronoun = "pronoun"
    spelling = "spelling"
    punctuation = "punctuation"
    capitalization = "capitalization"
    register = "register"
    other = "other"


class WriteError(BaseModel):
    original: str
    correction: str
    category: ErrorCategory
    explanation: str


class WriteOut(BaseModel):
    corrected: str
    errors: list[WriteError] = Field(default_factory=list)
    overall_feedback: str
