#!/usr/bin/env python3
"""Benchmark the Write (correction) task against an OpenAI-compatible endpoint.

Stdlib only so it runs on the server without a venv.

  python3 bench.py --base-url http://127.0.0.1:11434/v1 --model qwen3:4b --out results/qwen3-4b.jsonl
"""
import argparse
import json
import re
import statistics
import string
import sys
import time
import urllib.request
from pathlib import Path

CATEGORIES = [
    "article", "preposition", "verb_tense", "verb_form", "subject_verb_agreement",
    "word_order", "false_friend", "collocation", "word_choice", "plural_countable",
    "pronoun", "spelling", "punctuation", "capitalization", "register", "other",
]

SCHEMA = {
    "type": "object",
    "properties": {
        "corrected": {"type": "string"},
        "errors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "original": {"type": "string"},
                    "correction": {"type": "string"},
                    "category": {"type": "string", "enum": CATEGORIES},
                    "explanation": {"type": "string"},
                },
                "required": ["original", "correction", "category", "explanation"],
            },
        },
        "overall_feedback": {"type": "string"},
    },
    "required": ["corrected", "errors", "overall_feedback"],
}

SYSTEM = f"""You are an English tutor for native Spanish speakers.
Student level: B1 (CEFR). Write every explanation and the overall feedback in Spanish, short and clear, suited to a B1 student. Keep English examples in English.

Correct the student's English text. Make the minimum changes needed for it to be correct and natural; do not rewrite style that is already correct.
For each error report: the original fragment, the corrected fragment, one category, and a one or two sentence explanation of the rule (mention the Spanish interference when relevant, e.g. false friends or literal translations).
Allowed categories: {", ".join(CATEGORIES)}.
If the text has no errors, return it unchanged with an empty errors list.
Answer only with JSON matching the schema."""


def post_stream(base_url, api_key, payload, timeout):
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    t0 = time.monotonic()
    ttft = None
    content = []
    reasoning_chars = 0
    usage = None
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw in resp:
            line = raw.decode().strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            chunk = json.loads(data)
            if chunk.get("usage"):
                usage = chunk["usage"]
            for choice in chunk.get("choices", []):
                d = choice.get("delta", {})
                reasoning_chars += len(d.get("reasoning") or d.get("reasoning_content") or "")
                delta = d.get("content")
                if delta:
                    if ttft is None:
                        ttft = time.monotonic() - t0
                    content.append(delta)
    return "".join(content), ttft, time.monotonic() - t0, usage, reasoning_chars


def norm(s):
    return " ".join(s.lower().translate(str.maketrans("", "", string.punctuation)).split())


def check_schema(obj):
    problems = []
    if not isinstance(obj, dict):
        return ["not an object"]
    for key in SCHEMA["required"]:
        if key not in obj:
            problems.append(f"missing {key}")
    for i, err in enumerate(obj.get("errors") or []):
        if not isinstance(err, dict):
            problems.append(f"errors[{i}] not an object")
            continue
        for key in ("original", "correction", "category", "explanation"):
            if key not in err:
                problems.append(f"errors[{i}] missing {key}")
        if err.get("category") not in CATEGORIES:
            problems.append(f"errors[{i}] bad category {err.get('category')!r}")
    return problems


def run_one(args, item):
    system = SYSTEM + ("\n/no_think" if args.no_think_tag else "")
    payload = {
        "model": args.model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": item["text"]},
        ],
        "temperature": 0.2,
        "stream": True,
        "stream_options": {"include_usage": True},
        **args.extra,
    }
    if not args.no_schema:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "correction", "schema": SCHEMA, "strict": True},
        }
    rec = {"id": item["id"], "model": args.model, "schema_mode": not args.no_schema}
    try:
        text, ttft, total, usage, reasoning_chars = post_stream(args.base_url, args.api_key, payload, args.timeout)
    except Exception as e:  # noqa: BLE001 - benchmark records any failure
        rec.update(ok=False, error=f"{type(e).__name__}: {e}")
        return rec
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    out_tokens = (usage or {}).get("completion_tokens")
    rec.update(ok=True, ttft_s=ttft, total_s=total, completion_tokens=out_tokens,
               prompt_tokens=(usage or {}).get("prompt_tokens"), reasoning_chars=reasoning_chars, raw=text)
    if out_tokens and ttft is not None and total > ttft:
        rec["tok_per_s"] = out_tokens / (total - ttft)
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as e:
        rec.update(json_valid=False, error=str(e))
        return rec
    problems = check_schema(obj)
    rec.update(json_valid=True, schema_valid=not problems, schema_problems=problems, output=obj)
    if isinstance(obj, dict):
        predicted = {e.get("category") for e in obj.get("errors") or [] if isinstance(e, dict)}
        expected = set(item["categories"])
        rec["category_recall"] = len(predicted & expected) / len(expected)
        rec["category_precision"] = len(predicted & expected) / len(predicted) if predicted else 0.0
        corrected = obj.get("corrected", "")
        rec["exact_match"] = norm(corrected) == norm(item["reference"])
        rec["changed"] = norm(corrected) != norm(item["text"])
    return rec


def summarize(model, recs):
    ok = [r for r in recs if r.get("ok")]
    def mean(key, rows=ok):
        vals = [r[key] for r in rows if r.get(key) is not None]
        return round(statistics.mean(vals), 3) if vals else None
    def pct(key, rows=ok):
        return round(100 * sum(1 for r in rows if r.get(key)) / len(rows), 1) if rows else None
    totals = sorted(r["total_s"] for r in ok)
    return {
        "model": model,
        "n": len(recs), "ok": len(ok),
        "json_valid_pct": pct("json_valid"), "schema_valid_pct": pct("schema_valid"),
        "ttft_s_mean": mean("ttft_s"), "total_s_mean": mean("total_s"),
        "total_s_p90": round(totals[int(0.9 * (len(totals) - 1))], 1) if totals else None,
        "tok_per_s_mean": mean("tok_per_s"), "reasoning_chars_mean": mean("reasoning_chars"), "completion_tokens_mean": mean("completion_tokens"),
        "category_recall_mean": mean("category_recall"), "category_precision_mean": mean("category_precision"),
        "exact_match_pct": pct("exact_match"), "changed_pct": pct("changed"),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    p.add_argument("--api-key", default="ollama")
    p.add_argument("--model", required=True)
    p.add_argument("--set", default=str(Path(__file__).with_name("write_set.jsonl")))
    p.add_argument("--limit", type=int)
    p.add_argument("--timeout", type=float, default=300)
    p.add_argument("--no-schema", action="store_true", help="omit response_format (prompt-only JSON)")
    p.add_argument("--no-warmup", action="store_true")
    p.add_argument("--no-think-tag", action="store_true", help="append /no_think to the system prompt (Qwen3)")
    p.add_argument("--extra", type=json.loads, default={}, help='extra request fields, e.g. \'{"reasoning_effort": "none"}\'')
    p.add_argument("--out", required=True)
    args = p.parse_args()

    items = [json.loads(line) for line in Path(args.set).read_text().splitlines() if line.strip()]
    if args.limit:
        items = items[: args.limit]

    if not args.no_warmup:  # load the model into RAM so the first item isn't penalised
        run_one(args, {"id": 0, "text": "Hello, how are you?", "reference": "", "categories": ["other"]})

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    recs = []
    with out.open("w") as f:
        for item in items:
            rec = run_one(args, item)
            recs.append(rec)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{args.model}] #{item['id']} ok={rec.get('ok')} schema={rec.get('schema_valid')} "
                  f"t={rec.get('total_s', 0):.1f}s rec={rec.get('category_recall')}", file=sys.stderr, flush=True)
    summary = summarize(args.model, recs)
    summary["schema_mode"] = not args.no_schema
    out.with_suffix(".summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
