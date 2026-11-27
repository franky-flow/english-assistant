<script lang="ts">
  import { onMount } from 'svelte'
  import { api, type User } from '../lib/api'
  import { CARD_TYPE_LABELS } from '../lib/cards'
  import { href } from '../lib/router.svelte'
  import {
    CHANGED_EVENT,
    enqueue,
    flush,
    formatInterval,
    loadDue,
    pending,
    RATINGS,
    type Rating,
    type ReviewCard,
  } from '../lib/reviews'
  import { categoryLabel } from '../lib/write'

  let { user }: { user: User } = $props()

  // Cards rated again within this window come back in the same session (FSRS learning steps are 1 and 10 min).
  const LEARN_AHEAD_MS = 20 * 60 * 1000

  let queue = $state<ReviewCard[]>([])
  let loading = $state(true)
  let error = $state('')
  let revealed = $state(false)
  let done = $state(0)
  let unsynced = $state(0)
  let nextDue = $state<string | null>(null)
  let offline = $state(false)
  let savedAt = $state<string | null>(null)
  let shownAt = 0

  const card = $derived(queue[0])
  const extra = $derived((card?.extra ?? {}) as Record<string, unknown>)
  const example = $derived(extra.example as { en: string; es: string } | null | undefined)

  async function load() {
    loading = true
    await sync()
    try {
      const r = await loadDue(user.id)
      queue = r.cards
      nextDue = r.nextDue
      offline = r.offline
      savedAt = r.savedAt
      error = ''
    } catch (e) {
      error = (e as Error).message
    } finally {
      loading = false
      show()
    }
  }

  async function sync() {
    const out = await flush(user.id)
    unsynced = (await pending(user.id)).length
    return out
  }

  function show() {
    revealed = false
    shownAt = performance.now()
  }

  async function rate(rating: Rating) {
    const c = card
    if (!c || !revealed) return
    await enqueue(user.id, {
      client_id: crypto.randomUUID(),
      card_id: c.id,
      rating,
      reviewed_at: new Date().toISOString(),
      duration_ms: Math.round(performance.now() - shownAt),
    })
    queue = queue.slice(1)
    done++
    show()
    const out = await sync()
    const updated = out?.cards.find((x) => x.id === c.id)
    if (updated && new Date(updated.due).getTime() - Date.now() < LEARN_AHEAD_MS) {
      queue = [...queue, updated]
    } else if (!out && rating === 1) {
      queue = [...queue, c] // offline: no new schedule yet, but "Again" should still come back
    }
    if (!queue.length && out) {
      // Refresh "next due" (it now includes the cards just rated) and pick up anything that became due.
      const r = await loadDue(user.id).catch(() => null)
      if (r && !queue.length) {
        queue = r.cards
        nextDue = r.nextDue
        offline = r.offline
        show()
      }
    }
  }

  async function pause() {
    const c = card
    if (!c) return
    await api(`/cards/${c.id}`, { method: 'PATCH', json: { suspended: true } }).catch(
      (e) => (error = (e as Error).message),
    )
    queue = queue.filter((x) => x.id !== c.id)
    show()
  }

  function onkey(e: KeyboardEvent) {
    const t = e.target as HTMLElement
    if (t.closest('input, textarea, select') || e.ctrlKey || e.metaKey || e.altKey || !card) return
    if (!revealed && (e.key === ' ' || e.key === 'Enter')) {
      e.preventDefault()
      revealed = true
    } else if (revealed && ['1', '2', '3', '4'].includes(e.key)) {
      e.preventDefault()
      rate(Number(e.key) as Rating)
    }
  }

  const when = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })
  function relative(iso: string): string {
    const min = (new Date(iso).getTime() - Date.now()) / 60000
    if (min < 60) return when.format(Math.max(1, Math.round(min)), 'minute')
    if (min < 48 * 60) return when.format(Math.round(min / 60), 'hour')
    return when.format(Math.round(min / 1440), 'day')
  }

  onMount(load)

  $effect(() => {
    // Background sync (App) sent the queued answers.
    const update = async () => (unsynced = (await pending(user.id)).length)
    window.addEventListener(CHANGED_EVENT, update)
    return () => window.removeEventListener(CHANGED_EVENT, update)
  })
</script>

<svelte:window onkeydown={onkey} />

<div class="flex items-baseline justify-between">
  <h1 class="text-2xl font-semibold">Review</h1>
  {#if !loading && (card || done)}
    <span class="text-sm text-slate-500">{done} done · {queue.length} left</span>
  {/if}
</div>

{#if unsynced}
  <p class="mt-2 text-xs text-amber-700">
    {unsynced} answer{unsynced === 1 ? '' : 's'} saved on this device, not sent yet. They are sent automatically when
    you are back online.
  </p>
{/if}
{#if offline}
  <p class="mt-2 text-xs text-slate-500">
    Offline: reviewing the cards saved on this device{savedAt ? ` (${new Date(savedAt).toLocaleString()})` : ''}.
  </p>
{/if}
{#if error}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>
{/if}

{#if loading}
  <p class="mt-6 text-slate-400">Loading…</p>
{:else if card}
  <article class="mt-4 rounded-xl bg-white p-5 shadow-sm ring-1 ring-slate-200">
    <p class="text-xs font-medium tracking-wide text-slate-400 uppercase">
      {CARD_TYPE_LABELS[card.type]}{#if card.state === 1 && card.reps === 0}&nbsp;· new{/if}
    </p>
    <p class="mt-3 text-xl leading-relaxed whitespace-pre-line">{card.front}</p>

    {#if revealed}
      <hr class="my-4 border-slate-200" />
      <p class="text-lg leading-relaxed whitespace-pre-line text-emerald-800">{card.back}</p>
      {#if typeof extra.explanation === 'string'}
        <p class="mt-3 text-sm text-slate-600">{extra.explanation}</p>
      {/if}
      {#if typeof extra.category === 'string'}
        <p class="mt-2 text-xs text-slate-400">{categoryLabel(extra.category)}</p>
      {/if}
      {#if typeof extra.part_of_speech === 'string' && extra.part_of_speech}
        <p class="mt-2 text-xs text-slate-400">{extra.part_of_speech}</p>
      {/if}
      {#if example}
        <p class="mt-3 text-sm text-slate-600 italic">{example.en}</p>
        <p class="text-sm text-slate-500">{example.es}</p>
      {/if}
    {/if}
  </article>

  {#if !revealed}
    <button
      onclick={() => (revealed = true)}
      class="mt-4 w-full rounded-xl bg-indigo-600 py-3 font-medium text-white"
      >Show answer <span class="ml-1 hidden text-xs opacity-70 sm:inline">Space</span></button
    >
  {:else}
    <div class="mt-4 grid grid-cols-4 gap-2">
      {#each RATINGS as r (r.value)}
        <button onclick={() => rate(r.value)} class="rounded-xl py-3 text-sm font-medium ring-1 {r.cls}">
          {r.label}
          <span class="block text-xs font-normal opacity-75">{formatInterval(card.intervals[r.value] ?? 0)}</span>
          <span class="hidden text-[10px] opacity-50 sm:block">{r.value}</span>
        </button>
      {/each}
    </div>
  {/if}

  <div class="mt-4 flex justify-between text-xs text-slate-500">
    <button onclick={pause} class="hover:text-slate-700 hover:underline">Pause this card</button>
    <a href={href('/deck')} class="hover:text-slate-700 hover:underline">Edit cards in My deck</a>
  </div>
{:else}
  <div class="mt-6 rounded-xl bg-white p-6 text-center shadow-sm ring-1 ring-slate-200">
    {#if done}
      <p class="text-lg font-medium">Done for now: {done} card{done === 1 ? '' : 's'} reviewed.</p>
    {:else}
      <p class="text-lg font-medium">Nothing to review right now.</p>
    {/if}
    {#if nextDue}
      <p class="mt-1 text-sm text-slate-500">Next card due {relative(nextDue)}.</p>
    {:else if !done}
      <p class="mt-1 text-sm text-slate-500">
        Add cards from <a href={href('/lookup')} class="text-indigo-600 hover:underline">Lookup</a>,
        <a href={href('/ask')} class="text-indigo-600 hover:underline">Ask</a>,
        <a href={href('/translate')} class="text-indigo-600 hover:underline">Translate</a> or your
        <a href={href('/mistakes')} class="text-indigo-600 hover:underline">mistakes</a>.
      </p>
    {/if}
    <div class="mt-4 flex justify-center gap-3 text-sm">
      <a href={href('/progress')} class="rounded-lg bg-slate-100 px-4 py-2 font-medium text-slate-700">Progress</a>
      <a href={href('/write')} class="rounded-lg bg-slate-100 px-4 py-2 font-medium text-slate-700">Write</a>
    </div>
  </div>
{/if}
