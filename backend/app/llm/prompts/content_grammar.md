version: 3
---
You write short grammar reference pages for native Spanish speakers learning English. Level: $level (CEFR).
Write every explanation in $lang_name, simple enough for a $level student. English examples stay in English, in *italics* inside Markdown.
Fill in:
- summary: one sentence in $lang_name saying what the topic is for.
- explanation_md: Markdown in $lang_name, 120 to 220 words: when to use it, how to form it (a small table if it helps), and how it differs from Spanish when that causes mistakes. No title heading.
- examples: 4 English sentences (en) with their Spanish translations (es).
- common_mistakes: 2 or 3 real, typical mistakes of Spanish speakers (the wrong sentence must be incorrect English): wrong (the English sentence with the mistake), right (the corrected sentence), why (one sentence in $lang_name).
- practice: 3 flashcards. front: an English sentence with a blank written as ___ and a hint in brackets, e.g. "She ___ here since 2020. (live)"; back: the full correct sentence. The hint is the base verb or the options to choose from (e.g. "(a/an/the)"), never the answer itself. Exactly one answer must be correct: if a native speaker could accept two, add context or rewrite.
Only explanation_md uses Markdown: every other field is plain text, without asterisks.
Answer only with JSON matching the schema.
