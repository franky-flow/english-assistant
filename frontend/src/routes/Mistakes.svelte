<script lang="ts">
  import { untrack } from 'svelte'
  import { api } from '../lib/api'
  import ErrorCard from '../lib/ErrorCard.svelte'
  import { href, route } from '../lib/router.svelte'
  import { categoryLabel, type Mistake } from '../lib/write'

  let counts = $state<Record<string, number>>({})
  let items = $state<Mistake[]>([])
  let category = $state<string | null>(untrack(() => route.query.get('category'))) // Progress links here
  let loading = $state(true)
  let error = $state('')

  const sorted = $derived(Object.entries(counts).sort((a, b) => b[1] - a[1]))
  const total = $derived(Object.values(counts).reduce((a, b) => a + b, 0))

  $effect(() => {
    const c = category
    loading = true
    api<{ counts: Record<string, number>; items: Mistake[] }>(`/mistakes${c ? `?category=${c}` : ''}`)
      .then((r) => {
        if (c !== category) return
        counts = r.counts
        items = r.items
        error = ''
      })
      .catch((e) => (error = (e as Error).message))
      .finally(() => (loading = false))
  })

  const fmt = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })
</script>

<h1 class="text-2xl font-semibold">Mistake log</h1>
<p class="mt-1 text-sm text-slate-500">Every mistake found in your Write texts, newest first.</p>

{#if error}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>
{:else if !loading && total === 0}
  <p class="mt-6 text-slate-600">
    Nothing yet. <a href={href('/write')} class="text-indigo-600 hover:underline">Write something</a> to get started.
  </p>
{:else}
  <div class="mt-4 flex flex-wrap gap-2">
    <button
      onclick={() => (category = null)}
      class="rounded-full px-3 py-1 text-sm {category === null
        ? 'bg-indigo-600 text-white'
        : 'bg-white text-slate-700 ring-1 ring-slate-200'}">All {total}</button
    >
    {#each sorted as [c, n] (c)}
      <button
        onclick={() => (category = c)}
        class="rounded-full px-3 py-1 text-sm {category === c
          ? 'bg-indigo-600 text-white'
          : 'bg-white text-slate-700 ring-1 ring-slate-200'}">{categoryLabel(c)} {n}</button
      >
    {/each}
  </div>

  <ul class="mt-4 space-y-3">
    {#each items as m (m.id)}
      <li>
        <p class="mb-1 text-xs text-slate-400">{fmt.format(new Date(m.created_at))}</p>
        <ErrorCard error={m} mistake={{ id: m.id, card_id: m.card_id }} />
      </li>
    {/each}
  </ul>
{/if}
