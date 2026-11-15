<script lang="ts">
  import { Allow, parse } from 'partial-json'
  import { onDestroy, untrack } from 'svelte'
  import { api, type Mode, type User } from '../lib/api'
  import DiffView from '../lib/DiffView.svelte'
  import ErrorCard from '../lib/ErrorCard.svelte'
  import HighlightEditor from '../lib/HighlightEditor.svelte'
  import { href } from '../lib/router.svelte'
  import { streamPost, type DoneMeta } from '../lib/sse'
  import type { DiffOp, FalseFriendNote, LTMatch, WriteResult } from '../lib/write'

  let { user }: { user: User } = $props()

  type Phase = 'idle' | 'checking' | 'queued' | 'streaming' | 'retrying' | 'done' | 'error'

  let text = $state('')
  let mode = $state<Mode>(untrack(() => user.default_mode)) // initial value only; changing it here is per-request
  let phase = $state<Phase>('idle')
  let queuePos = $state(0)
  let message = $state('')
  let ltMatches = $state<LTMatch[]>([])
  let ltAvailable = $state(true)
  let raw = $state('')
  let result = $state<WriteResult | null>(null)
  let diff = $state<DiffOp[]>([])
  let falseFriends = $state<FalseFriendNote[]>([])
  let meta = $state<DoneMeta | null>(null)
  let submitted = $state('')
  let elapsed = $state(0)

  let controller: AbortController | null = null
  let timer: ReturnType<typeof setInterval> | undefined
  let started = 0

  const busy = $derived(['checking', 'queued', 'streaming', 'retrying'].includes(phase))

  // Best-effort view of the answer while it streams in.
  const partial = $derived.by((): Partial<WriteResult> => {
    if (!raw) return {}
    try {
      return parse(raw, Allow.ALL) ?? {}
    } catch {
      return {}
    }
  })

  // --- live LanguageTool check while typing ----------------------------------------------------
  let checkSeq = 0
  let debounce: ReturnType<typeof setTimeout> | undefined
  $effect(() => {
    const t = text
    if (busy) return
    ltMatches = []
    clearTimeout(debounce)
    if (!t.trim()) return
    const seq = ++checkSeq
    debounce = setTimeout(async () => {
      try {
        const r = await api<{ available: boolean; matches: LTMatch[] }>('/write/check', {
          method: 'POST',
          json: { text: t },
        })
        if (seq === checkSeq && t === text) {
          ltMatches = r.matches
          ltAvailable = r.available
        }
      } catch {
        // The live check is a nicety; ignore failures.
      }
    }, 800)
  })

  function startTimer() {
    started = performance.now()
    elapsed = 0
    clearInterval(timer)
    timer = setInterval(() => (elapsed = (performance.now() - started) / 1000), 250)
  }

  async function submit() {
    if (busy || !text.trim()) return
    controller?.abort()
    controller = new AbortController()
    clearTimeout(debounce)
    checkSeq++
    submitted = text
    raw = ''
    result = null
    diff = []
    meta = null
    message = ''
    phase = 'checking'
    startTimer()
    try {
      for await (const ev of streamPost<WriteResult>('/write', { text, mode }, controller.signal)) {
        if (ev.event === 'lt') {
          const d = ev.data as { available: boolean; matches: LTMatch[] }
          ltMatches = d.matches
          ltAvailable = d.available
        } else if (ev.event === 'queued') {
          phase = 'queued'
          queuePos = ev.data.position
        } else if (ev.event === 'delta') {
          phase = 'streaming'
          raw += ev.data.text
        } else if (ev.event === 'retry') {
          phase = 'retrying'
          raw = ''
        } else if (ev.event === 'done') {
          result = ev.data.result
          meta = ev.data.meta
          diff = (ev.data.diff as DiffOp[]) ?? []
          falseFriends = (ev.data.false_friends as FalseFriendNote[]) ?? []
          phase = 'done'
        } else if (ev.event === 'error') {
          message = ev.data.message
          phase = 'error'
        }
      }
      if (busy) {
        phase = 'error'
        message = 'The connection closed before the answer finished.'
      }
    } catch (err) {
      if ((err as Error).name === 'AbortError') phase = 'idle'
      else {
        phase = 'error'
        message = (err as Error).message
      }
    } finally {
      clearInterval(timer)
    }
  }

  function cancel() {
    controller?.abort()
  }

  function edit() {
    phase = 'idle'
    result = null
    raw = ''
  }

  function startOver() {
    text = ''
    edit()
  }

  onDestroy(() => {
    controller?.abort()
    clearInterval(timer)
    clearTimeout(debounce)
  })

  const statusText = $derived.by(() => {
    const s = `${elapsed.toFixed(0)} s`
    switch (phase) {
      case 'checking':
        return 'Checking…'
      case 'queued':
        return queuePos > 0 ? `Waiting for the model: ${queuePos} ahead of you · ${s}` : `Starting the model… ${s}`
      case 'streaming':
        return `Correcting… ${s}`
      case 'retrying':
        return `Fixing the answer format, one more try… ${s}`
      default:
        return ''
    }
  })

  const fallbackText: Record<string, string> = {
    cloud_not_configured: 'Deep mode is not set up yet, so the local model answered.',
    cloud_not_allowed: 'Deep mode is not enabled for your account, so the local model answered.',
    cloud_quota_exceeded: "You've used today's deep-mode quota, so the local model answered.",
  }
</script>

<div class="flex items-baseline justify-between">
  <h1 class="text-2xl font-semibold">Write</h1>
  <a href={href('/mistakes')} class="text-sm text-indigo-600 hover:underline">Mistake log</a>
</div>
<p class="mt-1 text-sm text-slate-500">
  Write in English. Underlines are instant; the full correction takes about half a minute.
</p>

<div class="mt-4 space-y-3">
  <HighlightEditor
    bind:value={text}
    matches={ltMatches}
    disabled={busy}
    placeholder="Yesterday I went to the library to buy a book…"
    onsubmit={submit}
  />

  {#if ltMatches.length && !result}
    <ul class="space-y-1 text-sm">
      {#each ltMatches as m (m.offset)}
        <li class="text-slate-600">
          <span class="font-medium text-amber-700">{text.slice(m.offset, m.offset + m.length)}</span>
          {#if m.replacements.length}→ <span class="text-emerald-700">{m.replacements.join(', ')}</span>{/if}
          <span class="text-slate-500">· {m.message}</span>
        </li>
      {/each}
    </ul>
  {:else if !ltAvailable}
    <p class="text-xs text-slate-400">Instant check unavailable right now.</p>
  {/if}

  <div class="flex flex-wrap items-center gap-3">
    {#if busy}
      <button onclick={cancel} class="rounded-lg bg-slate-200 px-4 py-2 font-medium text-slate-700">Cancel</button>
    {:else}
      <button
        onclick={submit}
        disabled={!text.trim()}
        class="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white disabled:opacity-40">Correct</button
      >
    {/if}
    {#if user.cloud_allowed}
      <select bind:value={mode} disabled={busy} class="rounded-lg border border-slate-300 px-3 py-2 text-sm">
        <option value="quick">Quick (local)</option>
        <option value="deep">Deep (cloud)</option>
      </select>
    {/if}
    <span class="text-sm text-slate-500" aria-live="polite">{statusText}</span>
    <span class="ml-auto hidden text-xs text-slate-400 sm:inline">Ctrl+Enter</span>
  </div>
</div>

{#if phase === 'error'}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{message}</p>
{/if}

{#if (phase === 'streaming' || phase === 'retrying') && partial.corrected}
  <section class="mt-6 opacity-70">
    <h2 class="text-sm font-medium text-slate-500">Corrected</h2>
    <p class="mt-1 leading-relaxed">{partial.corrected}</p>
    {#if partial.errors?.length}
      <ul class="mt-4 space-y-3">
        {#each partial.errors as e, i (i)}<li><ErrorCard error={e} /></li>{/each}
      </ul>
    {/if}
  </section>
{/if}

{#if result && meta}
  <section class="mt-6 space-y-4">
    <div class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
      <h2 class="text-sm font-medium text-slate-500">Corrected</h2>
      <div class="mt-1"><DiffView ops={diff} /></div>
    </div>

    {#if result.errors.length}
      <ul class="space-y-3">
        {#each result.errors as e, i (i)}<li><ErrorCard error={e} /></li>{/each}
      </ul>
    {:else}
      <p class="rounded-lg bg-emerald-50 p-3 text-emerald-800">No mistakes found.</p>
    {/if}

    <p class="text-slate-700">{result.overall_feedback}</p>

    {#if falseFriends.length}
      <div class="rounded-xl bg-amber-50 p-4 ring-1 ring-amber-200">
        <h2 class="text-sm font-medium text-amber-900">Watch out: possible false friends</h2>
        <ul class="mt-2 space-y-1 text-sm text-amber-900">
          {#each falseFriends as ff (ff.word)}
            <li>
              <strong>{ff.word}</strong> = {ff.means}. For <em>{ff.trap}</em>, say <strong>{ff.instead}</strong>.
            </li>
          {/each}
        </ul>
      </div>
    {/if}

    {#if meta.fallback_reason}
      <p class="text-xs text-amber-700">{fallbackText[meta.fallback_reason] ?? meta.fallback_reason}</p>
    {/if}
    <p class="text-xs text-slate-400">
      {meta.cached ? 'Instant (seen before)' : `${elapsed.toFixed(0)} s`} · {meta.profile === 'cloud'
        ? 'cloud'
        : 'local'} model
    </p>

    <div class="flex gap-3">
      <button onclick={edit} class="rounded-lg bg-slate-100 px-4 py-2 text-sm font-medium text-slate-700"
        >Edit and retry</button
      >
      <button onclick={startOver} class="rounded-lg bg-slate-100 px-4 py-2 text-sm font-medium text-slate-700"
        >New text</button
      >
    </div>
    {#if submitted !== text}
      <p class="text-xs text-slate-400">The correction is for the text as it was when you sent it.</p>
    {/if}
  </section>
{/if}
