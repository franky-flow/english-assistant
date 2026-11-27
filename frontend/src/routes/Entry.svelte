<script lang="ts">
  import { api } from '../lib/api'
  import type { AskResult } from '../lib/ask'
  import AskView from '../lib/AskView.svelte'
  import type { MistakeRef } from '../lib/cards'
  import { KIND_LABELS, redoPath, type EntryDetail } from '../lib/history'
  import type { LookupResult } from '../lib/lookup'
  import LookupView from '../lib/LookupView.svelte'
  import { href, navigate, route } from '../lib/router.svelte'
  import type { TranslateResult } from '../lib/translate'
  import TranslateView from '../lib/TranslateView.svelte'
  import type { DiffOp, FalseFriendNote, WriteResult } from '../lib/write'
  import WriteResultView from '../lib/WriteResultView.svelte'

  let entry = $state<EntryDetail | null>(null)
  let error = $state('')

  $effect(() => {
    const id = Number(route.query.get('id'))
    entry = null
    error = ''
    if (!id) {
      error = 'Entry not found.'
      return
    }
    api<EntryDetail>(`/entries/${id}`)
      .then((e) => (entry = e))
      .catch((e) => (error = (e as Error).message))
  })

  async function remove() {
    if (!entry || !confirm('Delete this entry? Its mistakes leave the log; cards you made from it stay.')) return
    await api(`/entries/${entry.id}`, { method: 'DELETE' })
    navigate('/history', true)
  }

  const fmt = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
</script>

<a href={href('/history')} class="text-sm text-indigo-600 hover:underline">← History</a>

{#if error}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>
{:else if entry}
  <div class="mt-3 flex items-baseline gap-2 text-sm text-slate-500">
    <span class="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-600">{KIND_LABELS[entry.kind]}</span>
    {fmt.format(new Date(entry.created_at))} · {entry.profile} model
  </div>
  <blockquote class="mt-3 border-l-4 border-slate-200 pl-3 whitespace-pre-wrap text-slate-700">{entry.input}</blockquote>

  <section class="mt-4">
    {#if entry.kind === 'write'}
      <WriteResultView
        result={entry.output as unknown as WriteResult}
        diff={(entry.extra.diff as DiffOp[]) ?? []}
        falseFriends={(entry.extra.false_friends as FalseFriendNote[]) ?? []}
        mistakes={(entry.extra.mistakes as MistakeRef[]) ?? []}
      />
    {:else if entry.kind === 'lookup'}
      <LookupView result={entry.output as unknown as LookupResult} entryId={entry.id} />
    {:else if entry.kind === 'translate'}
      <TranslateView result={entry.output as unknown as TranslateResult} source={entry.input} entryId={entry.id} />
    {:else}
      <AskView result={entry.output as unknown as AskResult} entryId={entry.id} />
    {/if}
  </section>

  <div class="mt-6 flex gap-3">
    <a href={href(redoPath(entry.kind, entry.input))} class="rounded-lg bg-slate-100 px-4 py-2 text-sm font-medium text-slate-700"
      >Redo</a
    >
    <button onclick={remove} class="rounded-lg px-4 py-2 text-sm font-medium text-rose-700 hover:bg-rose-50">Delete</button>
  </div>
{:else}
  <p class="mt-4 text-slate-400">Loading…</p>
{/if}
