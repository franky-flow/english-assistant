<script lang="ts">
  import { renderMarkdown } from '../lib/ask'
  import CardButton from '../lib/CardButton.svelte'
  import {
    addItemCards,
    fetchItem,
    KIND_LABELS,
    type ExplainedData,
    type ItemDetail,
    type PhrasalVerbData,
  } from '../lib/content'
  import { href, route } from '../lib/router.svelte'

  let item = $state<ItemDetail | null>(null)
  let error = $state('')

  $effect(() => {
    const kind = route.query.get('kind') ?? ''
    const key = route.query.get('key') ?? ''
    item = null
    fetchItem(kind, key)
      .then((r) => (item = r))
      .catch((e) => (error = (e as Error).message))
  })

  const pv = $derived(item?.kind === 'phrasal_verb' ? (item.data as PhrasalVerbData) : null)
  const ex = $derived(item && item.kind !== 'phrasal_verb' ? (item.data as ExplainedData) : null)
  const html = $derived(ex ? renderMarkdown(ex.explanation_md) : '')
  const askLink = $derived(item ? `/ask?q=${encodeURIComponent(item.title)}` : '/ask')
</script>

{#if error}
  <p class="rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>
{:else if !item}
  <p class="text-slate-400">Loading…</p>
{:else}
  <a href={href(`/learn?kind=${item.kind}`)} class="text-sm text-indigo-600 hover:underline"
    >← {KIND_LABELS[item.kind]}</a
  >
  <div class="mt-2 flex flex-wrap items-baseline gap-x-3">
    <h1 class="text-2xl font-semibold">{item.title}</h1>
    <span class="text-sm text-slate-500">{item.level}</span>
  </div>

  {#if pv}
    <p class="mt-1 text-lg text-emerald-800">{pv.spanish.join(', ')}</p>
    <ol class="mt-4 space-y-3">
      {#each pv.meanings as m, i (i)}
        <li class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
          <p class="font-medium">{m.definition}</p>
          <p class="text-sm text-emerald-800">{m.spanish}</p>
          <p class="mt-2 text-sm text-slate-600">
            <code class="rounded bg-slate-100 px-1.5 py-0.5">{m.pattern}</code>
            <span class="ml-2 text-xs text-slate-500"
              >{m.separable ? 'separable: the object can go in the middle' : 'not separable'}</span
            >
          </p>
          <p class="mt-2 italic">{m.example}</p>
          <p class="text-sm text-slate-500">{m.example_es}</p>
        </li>
      {/each}
    </ol>
    {#if pv.formal}<p class="mt-3 text-sm text-slate-600">More formal: <i>{pv.formal}</i></p>{/if}
    {#if pv.note_es}<p class="mt-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{pv.note_es}</p>{/if}
    <div class="mt-4">
      <CardButton create={() => addItemCards(item!.kind, item!.key)} done={item.in_deck > 0} />
    </div>
  {:else if ex}
    <p class="mt-1 text-slate-600">{ex.summary}</p>
    <article class="mt-4 rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
      <div class="prose-answer">{@html html}</div>
    </article>

    {#if ex.examples.length}
      <section class="mt-5">
        <h2 class="text-sm font-medium text-slate-500">Examples</h2>
        <ul class="mt-2 space-y-2">
          {#each ex.examples as e, i (i)}
            <li>
              {#if e.word}<span class="mr-1 text-xs font-medium text-indigo-700">{e.word}</span>{/if}
              <span class="italic">{e.en}</span>
              <span class="block text-sm text-slate-500">{e.es}</span>
            </li>
          {/each}
        </ul>
      </section>
    {/if}

    {#if ex.common_mistakes.length}
      <section class="mt-5">
        <h2 class="text-sm font-medium text-slate-500">Common mistakes</h2>
        <ul class="mt-2 space-y-2">
          {#each ex.common_mistakes as m, i (i)}
            <li class="rounded-lg bg-white p-3 ring-1 ring-slate-200">
              <p><span class="text-rose-700 line-through">{m.wrong}</span> → <span class="text-emerald-700">{m.right}</span></p>
              <p class="mt-1 text-sm text-slate-600">{m.why}</p>
            </li>
          {/each}
        </ul>
      </section>
    {/if}

    {#if ex.practice.length}
      <section class="mt-5">
        <h2 class="text-sm font-medium text-slate-500">Practice cards</h2>
        <ul class="mt-2 space-y-1 text-sm">
          {#each ex.practice as p, i (i)}
            <li class="rounded-lg bg-slate-50 p-2">
              {p.front} <span class="text-slate-400" aria-hidden="true">→</span>
              <span class="text-slate-600">{p.back}</span>
            </li>
          {/each}
        </ul>
        <div class="mt-3">
          <CardButton
            create={() => addItemCards(item!.kind, item!.key)}
            label="Add {ex.practice.length} cards to my deck"
            done={item.in_deck > 0}
          />
        </div>
      </section>
    {/if}
  {/if}

  <p class="mt-6 text-sm text-slate-500">
    Still unsure? <a href={href(askLink)} class="text-indigo-600 hover:underline">Ask a question about it</a>.
  </p>
{/if}
