"""Benchmark the production Write prompt (same messages, hints and language retry as /write).

Runs inside the api container, so it uses the real LanguageTool and Ollama:

  docker compose -f deployment/compose.yml cp docs/benchmarks/write_set.jsonl api:/tmp/set.jsonl
  docker compose -f deployment/compose.yml exec api python -m app.write.bench /tmp/set.jsonl /tmp/out.jsonl

Scoring matches docs/benchmarks/bench.py (exact match after normalization, category recall/precision),
plus the explanation language before and after the retry. It bypasses the cache and the gate.
"""

import argparse
import asyncio
import json
import statistics
import string
import time

import httpx
from openai import AsyncOpenAI

from app.config import get_settings
from app.languagetool import LanguageTool
from app.llm.schema import clean_json_text, strict_json_schema
from app.write.false_friends import find_false_friends
from app.write.langcheck import detect
from app.write.prompt import build_messages, prompt_version
from app.write.routes import clean_result, language_check
from app.write.schema import WriteOut


def norm(s: str) -> str:
    return " ".join(s.lower().translate(str.maketrans("", "", string.punctuation)).split())


async def ask(client: AsyncOpenAI, model: str, extra: dict, messages: list[dict]) -> tuple[str, float, float]:
    t0 = time.monotonic()
    ttft = None
    parts: list[str] = []
    stream = await client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.2,
        stream=True,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "write", "schema": strict_json_schema(WriteOut), "strict": True},
        },
        extra_body=extra or None,
    )
    async for chunk in stream:
        for choice in chunk.choices:
            if choice.delta.content:
                ttft = ttft or time.monotonic() - t0
                parts.append(choice.delta.content)
    return clean_json_text("".join(parts)), ttft or 0.0, time.monotonic() - t0


async def run_one(client, s, lt, item, lang: str, level: str) -> dict:
    text = item["text"]
    matches = await lt.check(text) or []
    msgs = build_messages(text, level, lang, matches, find_false_friends(text))
    rec: dict = {"id": item["id"], "lt_matches": len(matches)}
    raw, ttft, total = await ask(client, s.local_llm_model, s.local_llm_extra, msgs)
    data = WriteOut.model_validate_json(raw).model_dump(mode="json")
    explain = " ".join([e["explanation"] for e in data["errors"]] + [data["overall_feedback"]])
    rec.update(ttft_s=ttft, total_s=total, lang_first=detect(explain))
    if problem := language_check(lang)(data):
        retry_msgs = [*msgs, {"role": "assistant", "content": raw}, {"role": "user", "content": problem}]
        raw, _, t2 = await ask(client, s.local_llm_model, s.local_llm_extra, retry_msgs)
        data = WriteOut.model_validate_json(raw).model_dump(mode="json")
        rec["retry_s"] = t2
    data = clean_result(data)
    explain = " ".join([e["explanation"] for e in data["errors"]] + [data["overall_feedback"]])
    predicted = {e["category"] for e in data["errors"]}
    expected = set(item["categories"])
    rec.update(
        lang_final=detect(explain),
        exact_match=norm(data["corrected"]) == norm(item["reference"]),
        changed=norm(data["corrected"]) != norm(text),
        category_recall=len(predicted & expected) / len(expected),
        category_precision=len(predicted & expected) / len(predicted) if predicted else 0.0,
        output=data,
    )
    return rec


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("set")
    p.add_argument("out")
    p.add_argument("--lang", default="es")
    p.add_argument("--level", default="B1")
    p.add_argument("--limit", type=int)
    p.add_argument("--ids", type=lambda v: {int(x) for x in v.split(",")}, help="only these ids, e.g. 5,6,7")
    a = p.parse_args()
    s = get_settings()
    items = [json.loads(line) for line in open(a.set, encoding="utf-8") if line.strip()][: a.limit]  # noqa: ASYNC230
    if a.ids:
        items = [i for i in items if i["id"] in a.ids]  # noqa: ASYNC230 - CLI script
    client = AsyncOpenAI(base_url=s.local_llm_base_url, api_key="ollama", timeout=600, max_retries=0)
    recs = []
    async with httpx.AsyncClient(timeout=10) as http:
        lt = LanguageTool(http, s.languagetool_url)
        with open(a.out, "w", encoding="utf-8") as f:  # noqa: ASYNC230
            for item in items:
                try:
                    rec = await run_one(client, s, lt, item, a.lang, a.level)
                except Exception as e:  # noqa: BLE001 - benchmark records any failure
                    rec = {"id": item["id"], "error": repr(e)}
                recs.append(rec)
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                print(item["id"], rec.get("exact_match"), rec.get("lang_first"), rec.get("lang_final"), flush=True)
    ok = [r for r in recs if "error" not in r]

    def pct(key, val=True):
        return round(100 * sum(r.get(key) == val for r in ok) / len(ok), 1) if ok else None

    print(
        json.dumps(
            {
                "prompt_version": prompt_version(),
                "n": len(recs),
                "ok": len(ok),
                "exact_match_pct": pct("exact_match"),
                "changed_pct": pct("changed"),
                "category_recall": round(statistics.mean(r["category_recall"] for r in ok), 3),
                "category_precision": round(statistics.mean(r["category_precision"] for r in ok), 3),
                f"lang_{a.lang}_first_pct": pct("lang_first", a.lang),
                f"lang_{a.lang}_final_pct": pct("lang_final", a.lang),
                "retries": sum("retry_s" in r for r in ok),
                "ttft_s_mean": round(statistics.mean(r["ttft_s"] for r in ok), 1),
                "total_s_mean": round(statistics.mean(r["total_s"] for r in ok), 1),
                "fixed_5_and_7": {r["id"]: r["exact_match"] for r in ok if r["id"] in (5, 7)},
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
