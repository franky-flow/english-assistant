<script lang="ts">
  import { api } from '../lib/api'
  import { KIND_LABELS, type EntryKind, type EntrySummary } from '../lib/history'
  import { href } from '../lib/router.svelte'

  let kind = $state<EntryKind | null>(null)
  let q = $state('')
  let items = $state<EntrySummary[]>([])
  let cursor = $state<number | null>(null)
  let loading = $state(true) // until the first page arrives, so "Nothing yet" doesn't flash
  let error = $state('')
  let seq = 0

  async function load(more = false) {
    const mine = ++seq
    loading = true
    const params = new URLSearchParams()
    if (kind) params.set('kind', kind)
    if (q.trim()) params.set('q', q.trim())
    if (more && cursor) params.set('cursor', String(cursor))
    try {
      const page = await api<{ items: EntrySummary[]; next_cursor: number | null }>(`/entries?${params}`)
      if (mine !== seq) return
      items = more ? [...items, ...page.items] : page.items
      cursor = page.next_cursor
      error = ''
    } catch (e) {
      error = (e as Error).message
    } finally {
      if (mine === seq) loading = false
    }
  }

  // Reload when the filter or (debounced) search changes.
  let debounce: ReturnType<typeof setTimeout> | undefined
  $effect(() => {
    void kind
    void q
    clearTimeout(debounce)
    debounce = setTimeout(() => load(), 300)
    return () => clearTimeout(debounce)
  })

  const fmt = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
  const kinds: (EntryKind | null)[] = [null, 'write', 'lookup', 'ask', 'translate']
</script>

<h1 class="text-2xl font-semibold">History</h1>
<p class="mt-1 text-sm text-slate-500">Everything you've corrected, looked up, asked or translated. Opening an entry is instant.</p>

<div class="mt-4 flex flex-wrap items-center gap-2">
  <input
    bind:value={q}
    type="search"
    placeholder="Search…"
    class="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 focus:border-indigo-500 focus:outline-none"
  />
  {#each kinds as k (k)}
    <button
      onclick={() => (kind = k)}
      class="rounded-full px-3 py-1 text-sm {kind === k ? 'bg-indigo-600 text-white' : 'bg-white text-slate-700 ring-1 ring-slate-200'}"
      >{k ? KIND_LABELS[k] : 'All'}</button
    >
  {/each}
</div>

{#if error}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>
{:else if !loading && !items.length}
  <p class="mt-6 text-slate-600">{q || kind ? 'Nothing matches.' : 'Nothing yet.'}</p>
{/if}

<ul class="mt-4 space-y-2">
  {#each items as e (e.id)}
    <li>
      <a
        href={href(`/history/entry?id=${e.id}`)}
        class="block rounded-xl bg-white p-3 shadow-sm ring-1 ring-slate-200 transition hover:ring-indigo-300"
      >
        <div class="flex items-baseline gap-2 text-xs text-slate-400">
          <span class="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-600">{KIND_LABELS[e.kind]}</span>
          {fmt.format(new Date(e.created_at))}
        </div>
        <p class="mt-1 line-clamp-2 font-medium">{e.input}</p>
        {#if e.summary}<p class="mt-0.5 line-clamp-1 text-sm text-slate-500">{e.summary}</p>{/if}
      </a>
    </li>
  {/each}
</ul>

{#if cursor}
  <button onclick={() => load(true)} disabled={loading} class="mt-4 w-full rounded-lg bg-slate-100 py-2 text-sm text-slate-700"
    >{loading ? 'Loading…' : 'Show more'}</button
  >
{/if}
