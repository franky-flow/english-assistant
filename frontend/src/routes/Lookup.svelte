<script lang="ts">
  import { onDestroy, onMount, untrack } from 'svelte'
  import type { Mode, User } from '../lib/api'
  import type { LookupResult } from '../lib/lookup'
  import LookupView from '../lib/LookupView.svelte'
  import ModeSelect from '../lib/ModeSelect.svelte'
  import ResultMeta from '../lib/ResultMeta.svelte'
  import { href, route } from '../lib/router.svelte'
  import { StreamTask } from '../lib/task.svelte'
  import ToolHeader from '../lib/ToolHeader.svelte'

  let { user }: { user: User } = $props()

  type Dir = 'auto' | 'en-es' | 'es-en'
  const task = new StreamTask<LookupResult>()
  let query = $state(untrack(() => route.query.get('q') ?? ''))
  let direction = $state<Dir>('auto')
  let mode = $state<Mode>(untrack(() => user.default_mode))
  let asked = $state<{ query: string; direction: Dir } | null>(null)
  // Whole sentences get a dictionary entry for one word; Translate is what the user wants.
  const isSentence = $derived(query.trim().split(/\s+/).length >= 4 || /[.?!]$/.test(query.trim()))

  async function submit(e?: SubmitEvent) {
    e?.preventDefault()
    if (task.busy || !query.trim()) return
    asked = { query: query.trim(), direction }
    await task.run('/lookup', { query, direction, mode })
  }

  function flip() {
    if (!task.result) return
    direction = task.result.direction === 'en-es' ? 'es-en' : 'en-es'
    query = asked?.query ?? query
    submit()
  }

  onMount(() => {
    if (query.trim()) submit() // opened from History or a link
  })
  onDestroy(() => task.destroy())
</script>

<ToolHeader path="/lookup" />
<p class="mt-3 text-sm text-slate-500">A word or short phrase, in English or Spanish. About 40 s the first time (translations show up sooner); instant after that.</p>

<form onsubmit={submit} class="mt-4 flex flex-wrap gap-3">
  <input
    bind:value={query}
    maxlength="100"
    placeholder="library, darse cuenta, get over…"
    autocapitalize="off"
    disabled={task.busy}
    class="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-lg focus:border-indigo-500 focus:outline-none"
  />
  <select bind:value={direction} disabled={task.busy} class="rounded-lg border border-slate-300 px-3 py-2 text-sm">
    <option value="auto">Detect language</option>
    <option value="en-es">English → Spanish</option>
    <option value="es-en">Spanish → English</option>
  </select>
  <ModeSelect {user} bind:mode disabled={task.busy} />
  {#if task.busy}
    <button type="button" onclick={() => task.cancel()} class="rounded-lg bg-slate-200 px-4 py-2 font-medium text-slate-700"
      >Cancel</button
    >
  {:else}
    <button disabled={!query.trim()} class="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white disabled:opacity-40"
      >Look up</button
    >
  {/if}
</form>
{#if isSentence && !task.busy}
  <p class="mt-2 text-sm text-slate-500">
    A whole sentence? <a href={href(`/translate?q=${encodeURIComponent(query.trim())}`)} class="text-indigo-600 hover:underline"
      >Translate it</a
    > instead.
  </p>
{/if}
<p class="mt-2 text-sm text-slate-500" aria-live="polite">{task.status('Looking up…')}</p>

{#if task.phase === 'error'}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{task.message}</p>
{/if}

{#if task.result && task.meta}
  <section class="mt-4 space-y-3">
    <LookupView result={task.result} entryId={(task.extra.entry_id as number) ?? null} />
    <div class="flex flex-wrap items-center gap-3">
      <ResultMeta meta={task.meta} elapsed={task.elapsed} />
      <button onclick={flip} class="text-xs text-indigo-600 hover:underline">
        Wrong language? Look it up as {task.result.direction === 'en-es' ? 'Spanish → English' : 'English → Spanish'}
      </button>
    </div>
  </section>
{:else if task.busy && task.partial.headword}
  <section class="mt-4 opacity-70"><LookupView result={task.partial} /></section>
{/if}
