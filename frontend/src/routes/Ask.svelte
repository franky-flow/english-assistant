<script lang="ts">
  import { onDestroy, onMount, untrack } from 'svelte'
  import type { Mode, User } from '../lib/api'
  import type { AskResult } from '../lib/ask'
  import AskView from '../lib/AskView.svelte'
  import { itemPath, searchContent, type ItemSummary } from '../lib/content'
  import ModeSelect from '../lib/ModeSelect.svelte'
  import ResultMeta from '../lib/ResultMeta.svelte'
  import { href, route } from '../lib/router.svelte'
  import { StreamTask } from '../lib/task.svelte'
  import ToolHeader from '../lib/ToolHeader.svelte'

  let { user }: { user: User } = $props()

  const task = new StreamTask<AskResult>()
  let question = $state(untrack(() => route.query.get('q') ?? ''))
  let mode = $state<Mode>(untrack(() => user.default_mode))
  let pages = $state<ItemSummary[]>([])

  const samples = ['make or do?', '¿Cuándo uso el present perfect?', 'say vs tell', 'since or for?']

  // Related-topic links change ?q= while this page is open.
  $effect(() => {
    const q = route.query.get('q')
    if (q && q !== untrack(() => question)) {
      question = q
      untrack(() => submit())
    }
  })

  async function submit(e?: SubmitEvent) {
    e?.preventDefault()
    if (task.busy || !question.trim()) return
    // Ready-made pages show up at once, while the model takes its ~40 s.
    pages = []
    searchContent(question)
      .then((r) => (pages = r))
      .catch(() => {})
    await task.run('/ask', { question, mode })
  }

  function onkeydown(e: KeyboardEvent) {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) submit()
  }

  onMount(() => {
    if (question.trim()) submit()
  })
  onDestroy(() => task.destroy())
</script>

<ToolHeader path="/ask" />
<p class="mt-3 text-sm text-slate-500">A grammar question or two words to compare. Answers take about 40 seconds.</p>

<form onsubmit={submit} class="mt-4 space-y-3">
  <textarea
    bind:value={question}
    {onkeydown}
    rows="3"
    maxlength="500"
    disabled={task.busy}
    placeholder="What's the difference between 'make' and 'do'?"
    class="w-full rounded-lg border border-slate-300 px-3 py-2 focus:border-indigo-500 focus:outline-none"
  ></textarea>
  {#if !question && !task.result}
    <p class="flex flex-wrap gap-2 text-sm">
      {#each samples as s (s)}
        <button type="button" onclick={() => (question = s)} class="rounded-full bg-white px-3 py-1 text-slate-600 ring-1 ring-slate-200"
          >{s}</button
        >
      {/each}
    </p>
  {/if}
  <div class="flex flex-wrap items-center gap-3">
    {#if task.busy}
      <button type="button" onclick={() => task.cancel()} class="rounded-lg bg-slate-200 px-4 py-2 font-medium text-slate-700"
        >Cancel</button
      >
    {:else}
      <button disabled={!question.trim()} class="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white disabled:opacity-40"
        >Ask</button
      >
    {/if}
    <ModeSelect {user} bind:mode disabled={task.busy} />
    <span class="text-sm text-slate-500" aria-live="polite">{task.status('Answering…')}</span>
    <span class="ml-auto hidden text-xs text-slate-400 sm:inline">Ctrl+Enter</span>
  </div>
</form>

{#if pages.length}
  <aside class="mt-4 rounded-lg bg-indigo-50 p-3 text-sm">
    <span class="text-indigo-900">Ready-made {pages.length === 1 ? 'page' : 'pages'}:</span>
    {#each pages as p, i (p.kind + p.key)}
      <a href={href(itemPath(p))} class="font-medium text-indigo-700 hover:underline">{p.title}</a
      >{i < pages.length - 1 ? ', ' : ''}
    {/each}
  </aside>
{/if}

{#if task.phase === 'error'}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{task.message}</p>
{/if}

{#if task.result && task.meta}
  <section class="mt-6 space-y-3">
    <AskView result={task.result} entryId={(task.extra.entry_id as number) ?? null} />
    <ResultMeta meta={task.meta} elapsed={task.elapsed} />
  </section>
{:else if task.busy && task.partial.answer_md}
  <section class="mt-6 opacity-70"><AskView result={task.partial} /></section>
{/if}
