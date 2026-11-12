import copy
import re
from typing import Any

from pydantic import BaseModel


def strict_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema adapted for OpenAI-style strict structured output.

    Strict mode needs every object to list all properties as required and to forbid extras.
    Optional fields stay nullable (anyOf [..., null]) so they can still be omitted semantically.
    """
    schema = copy.deepcopy(model.model_json_schema())

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                node["required"] = list(node["properties"])
                node["additionalProperties"] = False
            node.pop("default", None)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(schema)
    return schema


_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$")
_THINK = re.compile(r"<think>.*?</think>", re.S)


def clean_json_text(text: str) -> str:
    """Strip reasoning tags and markdown fences some models add despite structured output."""
    return _FENCE.sub("", _THINK.sub("", text)).strip()
