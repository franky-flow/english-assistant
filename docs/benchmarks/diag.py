import json, urllib.request, itertools, time
SCHEMA = {"type":"object","properties":{"corrected":{"type":"string"},"explanation":{"type":"string"}},"required":["corrected","explanation"]}
PROMPT = "Correct this English sentence written by a Spanish speaker and explain the error in Spanish: 'I am agree with you about this topic.'"
def run(model, threads, fmt):
    body = {"model": model, "prompt": PROMPT, "stream": False, "think": False,
            "options": {"num_thread": threads, "num_predict": 64, "temperature": 0}}
    if fmt: body["format"] = SCHEMA
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=json.dumps(body).encode(), headers={"Content-Type":"application/json"})
    t = time.monotonic()
    r = json.load(urllib.request.urlopen(req, timeout=900))
    return {"model": model, "threads": threads, "schema": fmt,
            "load_s": round(r.get("load_duration",0)/1e9,1),
            "prompt_tok": r.get("prompt_eval_count"), "prompt_tok_s": round(r.get("prompt_eval_count",0)/max(r.get("prompt_eval_duration",1)/1e9,1e-9),1),
            "gen_tok": r.get("eval_count"), "gen_tok_s": round(r.get("eval_count",0)/max(r.get("eval_duration",1)/1e9,1e-9),2),
            "wall_s": round(time.monotonic()-t,1)}
for model in ["gemma3:4b", "granite4.2:3b", "qwen3.5:4b"]:
    for threads, fmt in itertools.product([2, 4], [False, True]):
        try: print(json.dumps(run(model, threads, fmt)), flush=True)
        except Exception as e: print(json.dumps({"model": model, "threads": threads, "schema": fmt, "error": str(e)}), flush=True)
