from pydantic import BaseModel


class SuggestedCard(BaseModel):
    front: str
    back: str


class AskOut(BaseModel):
    answer_md: str
    examples: list[str]
    related_topics: list[str]
    suggested_cards: list[SuggestedCard]
