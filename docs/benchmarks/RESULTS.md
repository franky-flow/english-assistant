# Phase 0 — Local model benchmark results

Date: 2026-11-12. Host: `oci-server` (OCI Ampere A1, 4 × Neoverse-N1 with `asimddp` and no `i8mm`/SVE, 23 GB RAM, no GPU). Ollama 0.40.16, Q4 default tags, endpoint `/v1/chat/completions` with `response_format: json_schema`, temperature 0.2.

Task: the Write correction prompt from `bench.py` (CEFR B1, explanations in Spanish) over `write_set.jsonl`, which has 30 sentences with typical Spanish-speaker errors. Raw outputs are in `results/` and `speed/`.

## Decision

- **Local model: `gemma4:e4b`**, with thinking disabled (`reasoning_effort: "none"`).
- **`num_thread`: 3** by default, configurable. 4 is about 20% faster but leaves no core for the API, LanguageTool and Postgres, and collapses if another CPU-heavy service comes back (see "Threads" below).
- **Cloud (OpenRouter):** not benchmarked, because no key is configured yet. It stays the `deep` option. Choose the model when the key exists, using the same `bench.py --base-url https://openrouter.ai/api/v1`.

## Quality (30 sentences, all models at 2 threads)

| | gemma4:e4b | qwen3.5:4b | gemma3:4b | granite4.2:3b |
|---|---|---|---|---|
| Valid JSON / schema | 100% | 100% | 93% | 100% |
| Exact match with reference | **87%** | 80% | 37% | 37% |
| Changed the text at all | 97% | 97% | 87% | 53% |
| Category recall / precision | **0.75 / 0.77** | 0.72 / 0.67 | 0.48 / 0.43 | 0.37 / 0.43 |
| Explanations in Spanish (as instructed) | **91%** | 40% | 5% | 0% |
| Output tokens (mean) | 164 | 189 | 284 | 163 |

Notes from reading the outputs:
- **gemma4:e4b** gives accurate, concise explanations suited to B1, and points out Spanish interference where it matters (*"En español decimos 'Estoy de acuerdo', pero en inglés usamos solo 'I agree'."*). Two of its four "misses" (#24 register, #27 punctuation) are acceptable alternative corrections. Its real misses are the false friends *actually* (#5) and *library* (#7).
- **qwen3.5:4b** has serious failures: on #20 it translated the sentence into Spanish, and on #6 it invented an error. It mislabels collocations as false friends and often ignores the explanation language.
- **gemma3:4b** produces long outputs, two of them invalid JSON, and explains in English.
- **granite4.2:3b** is fast but left about half of the sentences uncorrected.
- **No model** caught *actually* = "currently" or *library* = "bookshop". False friends need extra help (see the actions below).

## Speed

### Threads (the critical finding)

`openclaw` was using 1.4–2.2 cores constantly at the time. With Ollama's default 4 threads, llama.cpp competed with it for cores and generation collapsed:

| Model | 2 threads | 4 threads (with openclaw running) |
|---|---|---|
| gemma3:4b | 6.2 tok/s | 0.8 tok/s |
| granite4.2:3b | 7.5 tok/s | 0.8 tok/s |
| qwen3.5:4b | 5.5 tok/s | 0.6 tok/s |

(`diag.jsonl`: native API, 64 tokens, schema on/off. The schema had no measurable cost.)

`openclaw` was stopped on 2026-11-12. gemma4:e4b on the freed CPU (5 sentences, `speed/`):

| num_thread | Time to first token | Total | tok/s |
|---|---|---|---|
| 2 | 10.5 s | 38.0 s | 5.6 |
| 3 | 7.2 s | 27.7 s | 7.7 |
| 4 | 5.4 s | 22.6 s | 9.2 |

### Thinking mode

qwen3.5 and gemma4 think by default. That cost 10.8 min per sentence for qwen3.5 (12,000 characters of reasoning) and 2.4 min for gemma4, with no quality gain observed. Sending `reasoning_effort: "none"` on `/v1` disables it. This is mandatory in the app config.

## What this means for v2

1. A **Write** request takes about 25–30 s end to end at 3 threads, and streaming starts after about 7 s. That's acceptable with streaming plus the instant LanguageTool pass, but requests are serialized, so with several users at once the queue-position event in the UI matters.
2. Lookup and Ask outputs are of similar size, so expect similar latency. Caching and pre-generated content remain important.
3. **False friends:** add a curated Spanish→English false-friend list (part of the pre-generated confusables content). The Write prompt should receive matching entries as hints, the same way it receives LanguageTool matches. Re-run this benchmark afterwards; #5 and #7 are the regression checks.
4. Prompt improvement for later: the language instruction is followed 91% of the time. Validate the explanation language and retry, or translate, if it drifts.
5. Production settings: a Modelfile with `PARAMETER num_thread 3`; `OLLAMA_NUM_PARALLEL=1`; `OLLAMA_MAX_LOADED_MODELS=1`; `OLLAMA_KEEP_ALIVE=-1` (cold load takes ~100 s; ollama-init preloads); memory limit 10 GB (gemma4:e4b uses about 7 GB loaded).

## Phase 2: production Write prompt (2026-11-15)

`python -m app.write.bench` inside the api container uses the exact `/write` messages, with LanguageTool notes, false-friend hints and the language retry. gemma4-ea, 3 threads, B1, Spanish:

| | Phase 0 prompt | Production prompt v1 |
|---|---|---|
| Exact match | 87% | 83% |
| Category recall / precision | 0.75 / 0.77 | 0.75 / 0.74 |
| Explanations in Spanish | 91% | **100%** (no retries needed) |
| Time to first token / total | 7.2 s / 27.7 s | 9.9 s / 32.9 s |

- The longer prompt (hints, delimiters) adds about 3 s to first token and 5 s in total.
- The language gain probably comes from the delimited user message: the hints rarely apply.
- **False friends #5 and #7 are still missed**, even with explicit hints and a v2 wording that told the model to decide from context (tested on #5 to #7, no change). So the app shows fixed false-friend notes from the list instead of relying on the model. With the "embarrassed" hint, #6 became "I am very pregnant", which has the right meaning but is not natural.
- #24 (register) and #27 (punctuation) remain acceptable alternatives.

## Phase 3: Lookup and Ask (2026-11-17)

Spot check on the server (gemma4:e4b, local), not a scored benchmark: Lookup `librería`, `actually`, `get over`, `darse cuenta`; Ask `since or for?`, `¿Cuándo uso el present perfect?`.

| | Prompt v1 | Prompt v2 |
|---|---|---|
| Lookup total / output tokens | 46 s / 288 | 41–45 s / 274–297 |
| Ask total / output tokens | 54 s / 313 | 39–43 s / 215–260 |

- v1 wrote a Lookup definition in English for a Spanish user ("A shop that sells books."). The language check missed it because a one-line definition is too short to vote on. v2 says "written in $lang_name" in each field line; all v2 definitions and notes were in Spanish.
- v1 Ask examples carried Spanish notes and asterisks; v2 asks for plain sentences and gets them.
- False friends are good in Lookup (library/librería, actually/actualmente), unlike in Write.
- Weak spots: "darse cuenta" labelled "phrasal verb"; the present perfect answer had a confusing sentence about *when*/*if*. Deep mode should do better.

## Phase 5: pre-generated content (2026-11-18)

Sample of 7 items with the local model (gemma4:e4b, 3 threads), read by hand: phrasal verbs *get over*, *put up with*, *come up with*; grammar *A, an or the* and *Present perfect or past simple* (Spanish and English variants); confusables *make / do* and *actually ≠ actualmente*.

| Kind | Calls per item | Output tokens per call | Time per item | Full list, local |
|---|---|---|---|---|
| Phrasal verb | 1 | ~245 | ~37 s | 319 × 37 s ≈ 3.3 h |
| Grammar topic | 2 (es, en) | ~600 | ~174 s | 64 × 174 s ≈ 3.1 h |
| Confusable | 2 (es, en) | ~490 | ~130 s | 61 × 130 s ≈ 2.2 h |

About 8.5 h for everything on the local model, i.e. one night, during which users' requests wait behind one item at a time.

Prompt v1 findings:
- **Phrasal verbs: good.** Correct meanings, patterns, separability and translations for *get over* and *come up with*. The Spanish tip (`note_es`) is often weak. *put up with* failed: the model gave meanings of *put up* ("Can you put me up for the night?") twice. The particle check caught it, so nothing wrong was saved.
- **Grammar: good to flawed, depending on the topic.** *Present perfect or past simple* was accurate (mistakes like *I have seen him yesterday*, sensible cards). *A, an or the* had a "mistake" that is correct English (*The car is fast* → *A car is fast*), a mistake whose wrong and right sentences were identical, and it missed the main article problems for Spanish speakers (*I am a teacher*, *Life is hard*).
- **Confusables: good.** *make / do* explains that "hacer" covers both; *actually* warns about "actualmente" and gives *currently*. One awkward correction (*Currently, I am eating now.*).
- Plain-text fields (examples, mistakes) came wrapped in `*asterisks*`.
- All explanations were in the requested language; no language retries were needed.

v2 changes: phrasal prompt asks for "exactly this phrasal verb" and meanings whose example misses a particle are dropped (the item fails only if none is left); grammar and confusable prompts say "real mistakes" and "plain text outside explanation_md"; `clean()` strips emphasis and drops no-op mistakes. Errors of judgement (a wrong rule, a missing key point) can't be caught by checks: that is what the owner's review in git, or the cloud model, is for.

Prompt v2 re-run of the same 7 items (same timings):
- *put up with* now passes on the first try; no asterisks in plain-text fields; no no-op mistakes.
- **Judgement errors remain and vary between runs.** *A, an or the* still presents correct English as a mistake (*The dog is a good friend* → *A dog is a good friend*) and says English "almost always" needs an article where Spanish doesn't (for generalisations it's the reverse: *Life is hard* vs *la vida es dura*). *actually ≠ actualmente* got worse than in v1: a self-contradicting Spanish summary and two practice cards where both options fit (*She ___ lives in New York*).
- Kept as starter content after reading every field: the 3 phrasal verbs, *Present perfect or past simple* and *make / do*. Dropped: *A, an or the* and *actually ≠ actualmente*.

Conclusion: the local model is fine for phrasal verbs (short, factual) but grammar and confusable pages need line-by-line review; about 2 in 4 sampled pages had an error a learner would absorb. Practice cards with two valid answers are the most common weak point. Recommendation stands: generate grammar and confusables with the cloud model, and review everything before it is published.

## Cloud model (2026-11-26)

`python -m app.write.bench --profile cloud --model <id> --extra '{"reasoning": {"enabled": false}}'` in the api container: the same 30 sentences and production Write prompt (B1, Spanish) as phase 2, through OpenRouter. Candidates: cheap models from different providers that support strict structured outputs (prices per million tokens on 2026-11-26).

| Model | Price in / out | Exact match | Categories found / correct | In Spanish | First token / total | #5 actually, #7 library | Cost, 30 sentences |
|---|---|---|---|---|---|---|---|
| **google/gemini-3.1-flash-lite** | $0.25 / $1.50 | **90%** | **0.85** / 0.83 | 100% | 0.8 s / 1.6 s | caught / caught | $0.012 |
| mistralai/mistral-small-2603 | $0.15 / $0.60 | 87% | 0.80 / 0.78 | 100% | 0.5 s / 1.5 s | caught / caught | $0.004 |
| openai/gpt-6-luna | $0.10 / $0.50 | 87% | 0.80 / 0.83 | 100% | 0.8 s / 1.4 s | missed / missed | $0.003 |
| anthropic/claude-haiku-5.5 | $0.10 / $0.50 | 80% | 0.85 / **0.90** | 100% | 1.0 s / 2.0 s | missed / see below | $0.007 |
| deepseek/deepseek-v4-flash | $0.09 / $0.18 | 80% | 0.75 / 0.80 | 90% | 1.5 s / 2.8 s | missed / missed | $0.001 |
| *local gemma4:e4b (phase 2)* | — | 83% | 0.75 / 0.74 | 100% | 9.9 s / 32.9 s | missed / missed | — |

Reading the answers to the hardest sentences (#5, #7, #13, #21, #24):
- **Gemini 3.1 Flash Lite**: both false friends caught (#7 says *bookstore* for the reference's *bookshop*, which is why it isn't an exact match), clear and accurate explanations, notes on Spanish interference (*make/do* ← "hacer").
- **Mistral Small**: also catches both, but one explanation is nonsense ("En español, la estructura es similar: 'No fui' (no 'no fui')").
- **Claude Haiku**: explains *library* correctly but leaves "library" in its corrected sentence; the explanation and the correction disagree.

**Chosen: `google/gemini-3.1-flash-lite`**, reasoning off (`cloud_llm_extra` default). About $0.0004 per correction and 20× faster than local. It is the `deep` mode, and it generated the pre-generated content: 444 items (744 answers, both languages for grammar and confusables) in about 8 minutes for **$0.46**, no failures, 2 retries.

Content quality versus the local model, on the pages the local model got wrong: *A, an or the* now covers generalisations (*I like coffee*, *Life is beautiful*) and professions (*He is a doctor*), with no false mistakes; *actually ≠ actualmente* is correct. Practice cards were still sometimes ambiguous (*I ___ live in a small apartment (actually/currently)*: both fit), so prompt v3 requires exactly one correct option with context that rules out the others; after that, the sampled cards were unambiguous. Occasional English errors remain (*The coffee is so hot to drink*), so every item is still reviewed before publishing (`backend/content/REVIEW.md`).

## Reproduce

```sh
docker run -d --name ollama-bench -p 127.0.0.1:11434:11434 -v ollama-bench:/root/.ollama ollama/ollama
docker exec ollama-bench ollama pull gemma4:e4b
printf 'FROM gemma4:e4b\nPARAMETER num_thread 3\n' | docker exec -i ollama-bench sh -c 'cat >/tmp/Mf && ollama create gemma4-t3 -f /tmp/Mf'
python3 bench.py --model gemma4-t3 --extra '{"reasoning_effort": "none"}' --out results/gemma4-t3.jsonl
```
