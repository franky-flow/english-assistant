<script lang="ts">
  import { api } from '../lib/api'
  import { addCard, CARD_TYPE_LABELS, type Card, type CardType } from '../lib/cards'

  let type = $state<CardType | null>(null)
  let q = $state('')
  let counts = $state<Record<string, number>>({})
  let items = $state<Card[]>([])
  let error = $state('')
  let loaded = $state(false)
  let seq = 0

  let newCard = $state({ front: '', back: '' })
  let editing = $state<{ id: number; front: string; back: string } | null>(null)

  const total = $derived(Object.values(counts).reduce((a, b) => a + b, 0))

  async function load() {
    const mine = ++seq
    const params = new URLSearchParams()
    if (type) params.set('type', type)
    if (q.trim()) params.set('q', q.trim())
    try {
      const r = await api<{ counts: Record<string, number>; items: Card[] }>(`/cards?${params}`)
      if (mine !== seq) return
      counts = r.counts
      items = r.items
      error = ''
    } catch (e) {
      error = (e as Error).message
    } finally {
      loaded = true
    }
  }

  let debounce: ReturnType<typeof setTimeout> | undefined
  $effect(() => {
    void type
    void q
    clearTimeout(debounce)
    debounce = setTimeout(load, 250)
    return () => clearTimeout(debounce)
  })

  async function create(e: SubmitEvent) {
    e.preventDefault()
    if (!newCard.front.trim() || !newCard.back.trim()) return
    const r = await addCard({ type: 'vocab', ...newCard }).catch((err) => ((error = err.message), null))
    if (!r) return
    if (!r.created) error = `“${r.card.front}” is already in your deck.`
    newCard = { front: '', back: '' }
    await load()
  }

  async function save() {
    if (!editing) return
    const { id, front, back } = editing
    await api(`/cards/${id}`, { method: 'PATCH', json: { front, back } })
    editing = null
    await load()
  }

  async function toggleSuspend(c: Card) {
    await api(`/cards/${c.id}`, { method: 'PATCH', json: { suspended: !c.suspended } })
    await load()
  }

  async function remove(c: Card) {
    if (!confirm(`Delete the card “${c.front}”?`)) return
    await api(`/cards/${c.id}`, { method: 'DELETE' })
    await load()
  }

  const types = Object.keys(CARD_TYPE_LABELS) as CardType[]
</script>

<h1 class="text-2xl font-semibold">My deck</h1>
<p class="mt-1 text-sm text-slate-500">Cards you'll practise in Review (coming next). Add them from Lookup, Ask and your mistakes, or here.</p>

<form onsubmit={create} class="mt-4 grid gap-2 rounded-xl bg-white p-3 shadow-sm ring-1 ring-slate-200 sm:grid-cols-[1fr_1fr_auto]">
  <input bind:value={newCard.front} maxlength="500" placeholder="English (e.g. bookshop)" class="rounded-lg border border-slate-300 px-3 py-2" />
  <input bind:value={newCard.back} maxlength="2000" placeholder="Meaning (e.g. librería)" class="rounded-lg border border-slate-300 px-3 py-2" />
  <button disabled={!newCard.front.trim() || !newCard.back.trim()} class="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white disabled:opacity-40"
    >Add</button
  >
</form>

<div class="mt-4 flex flex-wrap items-center gap-2">
  <input bind:value={q} type="search" placeholder="Search cards…" class="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2" />
  <button
    onclick={() => (type = null)}
    class="rounded-full px-3 py-1 text-sm {type === null ? 'bg-indigo-600 text-white' : 'bg-white text-slate-700 ring-1 ring-slate-200'}"
    >All {total}</button
  >
  {#each types.filter((t) => counts[t]) as t (t)}
    <button
      onclick={() => (type = t)}
      class="rounded-full px-3 py-1 text-sm {type === t ? 'bg-indigo-600 text-white' : 'bg-white text-slate-700 ring-1 ring-slate-200'}"
      >{CARD_TYPE_LABELS[t]} {counts[t]}</button
    >
  {/each}
</div>

{#if error}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>
{/if}
{#if loaded && !items.length}
  <p class="mt-6 text-slate-600">{q || type ? 'No cards match.' : 'No cards yet.'}</p>
{/if}

<ul class="mt-4 space-y-2">
  {#each items as c (c.id)}
    <li class="rounded-xl bg-white p-3 shadow-sm ring-1 ring-slate-200 {c.suspended ? 'opacity-50' : ''}">
      {#if editing?.id === c.id}
        <div class="grid gap-2">
          <textarea bind:value={editing.front} rows="2" class="rounded-lg border border-slate-300 px-3 py-2"></textarea>
          <textarea bind:value={editing.back} rows="2" class="rounded-lg border border-slate-300 px-3 py-2"></textarea>
          <div class="flex gap-2">
            <button onclick={save} class="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white">Save</button>
            <button onclick={() => (editing = null)} class="rounded-lg bg-slate-100 px-3 py-1.5 text-sm text-slate-700">Cancel</button>
          </div>
        </div>
      {:else}
        <div class="flex flex-wrap items-start gap-x-3 gap-y-1">
          <div class="min-w-0 flex-1">
            <p class="font-medium whitespace-pre-line">{c.front}</p>
            <p class="text-sm whitespace-pre-line text-slate-600">{c.back}</p>
          </div>
          <span class="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">{CARD_TYPE_LABELS[c.type]}</span>
        </div>
        <div class="mt-2 flex gap-3 text-xs">
          <button onclick={() => (editing = { id: c.id, front: c.front, back: c.back })} class="text-indigo-600 hover:underline">Edit</button>
          <button onclick={() => toggleSuspend(c)} class="text-slate-600 hover:underline">{c.suspended ? 'Resume' : 'Pause'}</button>
          <button onclick={() => remove(c)} class="text-rose-700 hover:underline">Delete</button>
        </div>
      {/if}
    </li>
  {/each}
</ul>
