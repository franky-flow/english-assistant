<script lang="ts">
  import { onDestroy, untrack } from 'svelte'
  import { api, type Mode, type User } from '../lib/api'
  import type { MistakeRef } from '../lib/cards'
  import ErrorCard from '../lib/ErrorCard.svelte'
  import HighlightEditor from '../lib/HighlightEditor.svelte'
  import ModeSelect from '../lib/ModeSelect.svelte'
  import ResultMeta from '../lib/ResultMeta.svelte'
  import { href, route } from '../lib/router.svelte'
  import { StreamTask } from '../lib/task.svelte'
  import type { DiffOp, FalseFriendNote, LTMatch, WriteResult } from '../lib/write'
  import WriteResultView from '../lib/WriteResultView.svelte'

  let { user }: { user: User } = $props()

  const task = new StreamTask<WriteResult>()
  // History's "Redo" links here with ?text=…
  let text = $state(untrack(() => route.query.get('text') ?? ''))
  let mode = $state<Mode>(untrack(() => user.default_mode)) // initial value only; changing it here is per-request
  let ltMatches = $state<LTMatch[]>([])
  let ltAvailable = $state(true)
  let submitted = $state('')

  // --- live LanguageTool check while typing ----------------------------------------------------
  let checkSeq = 0
  let debounce: ReturnType<typeof setTimeout> | undefined
  $effect(() => {
    const t = text
    if (task.busy) return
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

  async function submit() {
    if (task.busy || !text.trim()) return
    clearTimeout(debounce)
    checkSeq++
    submitted = text
    await task.run('/write', { text, mode }, (ev) => {
      if (ev.event === 'lt') {
        const d = ev.data as { available: boolean; matches: LTMatch[] }
        ltMatches = d.matches
        ltAvailable = d.available
      }
    })
  }

  function startOver() {
    text = ''
    task.reset()
  }

  onDestroy(() => {
    task.destroy()
    clearTimeout(debounce)
  })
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
    disabled={task.busy}
    placeholder="Yesterday I went to the library to buy a book…"
    onsubmit={submit}
  />

  {#if ltMatches.length && !task.result}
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
    {#if task.busy}
      <button onclick={() => task.cancel()} class="rounded-lg bg-slate-200 px-4 py-2 font-medium text-slate-700"
        >Cancel</button
      >
    {:else}
      <button
        onclick={submit}
        disabled={!text.trim()}
        class="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white disabled:opacity-40">Correct</button
      >
    {/if}
    <ModeSelect {user} bind:mode disabled={task.busy} />
    <span class="text-sm text-slate-500" aria-live="polite">{task.status('Correcting…')}</span>
    <span class="ml-auto hidden text-xs text-slate-400 sm:inline">Ctrl+Enter</span>
  </div>
</div>

{#if task.phase === 'error'}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{task.message}</p>
{/if}

{#if (task.phase === 'streaming' || task.phase === 'retrying') && task.partial.corrected}
  <section class="mt-6 opacity-70">
    <h2 class="text-sm font-medium text-slate-500">Corrected</h2>
    <p class="mt-1 leading-relaxed">{task.partial.corrected}</p>
    {#if task.partial.errors?.length}
      <ul class="mt-4 space-y-3">
        {#each task.partial.errors as e, i (i)}<li><ErrorCard error={e} /></li>{/each}
      </ul>
    {/if}
  </section>
{/if}

{#if task.result && task.meta}
  <section class="mt-6 space-y-4">
    <WriteResultView
      result={task.result}
      diff={(task.extra.diff as DiffOp[]) ?? []}
      falseFriends={(task.extra.false_friends as FalseFriendNote[]) ?? []}
      mistakes={(task.extra.mistakes as MistakeRef[]) ?? []}
    />
    <ResultMeta meta={task.meta} elapsed={task.elapsed} />

    <div class="flex gap-3">
      <button onclick={() => task.reset()} class="rounded-lg bg-slate-100 px-4 py-2 text-sm font-medium text-slate-700"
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
