<script lang="ts">
  import type { Mode } from '../lib/api'
  import { streamPost, type DoneMeta } from '../lib/sse'

  let text = $state('I am agree with you.')
  let mode = $state<Mode>('quick')
  let raw = $state('')
  let status = $state('')
  let result = $state<{ reply: string; language: string } | null>(null)
  let meta = $state<DoneMeta | null>(null)
  let controller: AbortController | null = null
  let started = 0

  async function run(e: SubmitEvent) {
    e.preventDefault()
    controller?.abort()
    controller = new AbortController()
    raw = ''
    result = null
    meta = null
    status = 'Sending…'
    started = performance.now()
    try {
      for await (const ev of streamPost<{ reply: string; language: string }>(
        '/admin/llm-test',
        { text, mode },
        controller.signal,
      )) {
        const secs = ((performance.now() - started) / 1000).toFixed(1)
        if (ev.event === 'queued') status = `Queued (position ${ev.data.position})…`
        else if (ev.event === 'delta') {
          raw += ev.data.text
          status = `Streaming… ${secs}s`
        } else if (ev.event === 'retry') status = 'Invalid answer, retrying…'
        else if (ev.event === 'done') {
          result = ev.data.result
          meta = ev.data.meta
          status = `Done in ${secs}s`
        } else if (ev.event === 'error') status = `Error: ${ev.data.message}`
      }
    } catch (err) {
      if ((err as Error).name !== 'AbortError') status = `Error: ${(err as Error).message}`
    }
  }
</script>

<h1 class="text-2xl font-semibold">LLM test</h1>
<p class="mt-1 text-sm text-slate-500">Checks routing, queueing, streaming and structured output end to end.</p>

<form onsubmit={run} class="mt-4 space-y-3">
  <textarea bind:value={text} rows="3" class="w-full rounded-lg border border-slate-300 p-3"></textarea>
  <div class="flex items-center gap-3">
    <select bind:value={mode} class="rounded-lg border border-slate-300 px-3 py-2">
      <option value="quick">quick (local)</option>
      <option value="deep">deep (cloud)</option>
    </select>
    <button class="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white">Run</button>
    <span class="text-sm text-slate-500">{status}</span>
  </div>
</form>

{#if raw}
  <pre class="mt-4 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs whitespace-pre-wrap text-slate-100">{raw}</pre>
{/if}
{#if result && meta}
  <div class="mt-4 rounded-lg bg-white p-4 ring-1 ring-slate-200">
    <p>{result.reply}</p>
    <p class="mt-2 text-xs text-slate-500">
      language: {result.language} · {meta.profile} / {meta.model}{meta.cached ? ' · cached' : ''}{meta.fallback_reason
        ? ` · fell back: ${meta.fallback_reason}`
        : ''}
    </p>
  </div>
{/if}
