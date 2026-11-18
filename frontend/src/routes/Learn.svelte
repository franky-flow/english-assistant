<script lang="ts">
  import { untrack } from 'svelte'
  import type { User } from '../lib/api'
  import {
    fetchList,
    itemPath,
    KIND_LABELS,
    LEVELS,
    type ContentKind,
    type ContentList,
  } from '../lib/content'
  import { href, navigate, route } from '../lib/router.svelte'

  let { user }: { user: User } = $props()

  const kinds = Object.keys(KIND_LABELS) as ContentKind[]
  const initialKind = untrack(() => route.query.get('kind')) as ContentKind | null
  let kind = $state<ContentKind>(initialKind && kinds.includes(initialKind) ? initialKind : 'grammar')
  let level = $state<string | null>(untrack(() => route.query.get('level')))
  let q = $state(untrack(() => route.query.get('q') ?? ''))
  let list = $state<ContentList | null>(null)
  let loading = $state(true)
  let error = $state('')

  let seq = 0
  $effect(() => {
    const params = { kind, level, q }
    const mine = ++seq
    loading = true
    const t = setTimeout(
      () => {
        fetchList(params.kind, params)
          .then((r) => {
            if (mine !== seq) return
            list = r
            error = ''
          })
          .catch((e) => mine === seq && (error = (e as Error).message))
          .finally(() => mine === seq && (loading = false))
        // Keep the filters in the URL so Back returns to the same list.
        const qs = new URLSearchParams({ kind: params.kind })
        if (params.level) qs.set('level', params.level)
        if (params.q.trim()) qs.set('q', params.q.trim())
        navigate(`/learn?${qs}`, true)
      },
      params.q ? 250 : 0,
    )
    return () => clearTimeout(t)
  })

  const total = $derived(Object.values(list?.counts ?? {}).reduce((a, b) => a + b, 0))
  const intro: Record<ContentKind, string> = {
    grammar: 'Short explanations of the grammar points Spanish speakers find hardest, with practice cards.',
    phrasal_verb: 'Common phrasal verbs with their meanings, how they are used, and Spanish translations.',
    confusable: 'Words that are easy to mix up, and false friends: English words that look Spanish but are not.',
  }
</script>

<h1 class="text-2xl font-semibold">Learn</h1>
<p class="mt-1 text-sm text-slate-500">{intro[kind]}</p>

<div class="mt-4 flex gap-1 border-b border-slate-200" role="tablist">
  {#each kinds as k (k)}
    <button
      role="tab"
      aria-selected={kind === k}
      onclick={() => {
        kind = k
        level = null
      }}
      class="-mb-px border-b-2 px-3 py-2 text-sm {kind === k
        ? 'border-indigo-600 font-medium text-indigo-700'
        : 'border-transparent text-slate-600 hover:text-slate-800'}">{KIND_LABELS[k]}</button
    >
  {/each}
</div>

<div class="mt-3 flex flex-wrap items-center gap-2">
  <input
    type="search"
    bind:value={q}
    placeholder="Search…"
    class="w-48 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
    aria-label="Search {KIND_LABELS[kind]}"
  />
  <button
    onclick={() => (level = null)}
    class="rounded-full px-3 py-1 text-sm ring-1 {level === null
      ? 'bg-indigo-50 text-indigo-700 ring-indigo-200'
      : 'text-slate-600 ring-slate-200'}">All {total ? `· ${total}` : ''}</button
  >
  {#each LEVELS as l (l)}
    {#if list?.counts[l]}
      <button
        onclick={() => (level = l)}
        class="rounded-full px-3 py-1 text-sm ring-1 {level === l
          ? 'bg-indigo-50 text-indigo-700 ring-indigo-200'
          : 'text-slate-600 ring-slate-200'}"
        >{l} · {list.counts[l]}{l === user.cefr_level ? ' (your level)' : ''}</button
      >
    {/if}
  {/each}
</div>

{#if error}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>
{:else if list && !list.items.length && !loading}
  <p class="mt-6 text-slate-500">
    {q ? 'Nothing matches that search.' : 'Nothing here yet: this content has not been generated.'}
  </p>
{:else if list}
  <ul class="mt-4 space-y-2 {loading ? 'opacity-60' : ''}">
    {#each list.items as it (it.key)}
      <li>
        <a
          href={href(itemPath(it))}
          class="flex items-baseline gap-3 rounded-lg bg-white p-3 ring-1 ring-slate-200 hover:ring-indigo-300"
        >
          <span class="w-7 shrink-0 text-xs font-medium text-slate-400">{it.level}</span>
          <span class="min-w-0 flex-1">
            <span class="font-medium">{it.title}</span>
            <span class="block truncate text-sm text-slate-500">{it.summary}</span>
          </span>
          {#if it.in_deck}<span class="shrink-0 text-xs text-emerald-700">✓ in deck</span>{/if}
        </a>
      </li>
    {/each}
  </ul>
{:else}
  <p class="mt-6 text-slate-400">Loading…</p>
{/if}
