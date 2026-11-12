#!/bin/sh
# Pull the base model (if missing) and create the app's model alias with a pinned thread count.
# On oci-server's 4 cores, oversubscribed threads cut generation ~10x (docs/benchmarks/RESULTS.md).
set -eu

ollama list | grep -q "^${BASE_MODEL} " || ollama pull "${BASE_MODEL}"

printf 'FROM %s\nPARAMETER num_thread %s\n' "${BASE_MODEL}" "${NUM_THREAD}" > /tmp/Modelfile
ollama create gemma4-ea -f /tmp/Modelfile
echo "gemma4-ea ready (base=${BASE_MODEL}, num_thread=${NUM_THREAD})"

# Preload into RAM so the first user request doesn't pay the ~100 s cold load.
ollama run --think=false gemma4-ea "Reply with OK." > /dev/null 2>&1  # quiet: the CLI spinner floods logs
echo "gemma4-ea loaded"
