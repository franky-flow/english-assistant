<script lang="ts">
  import { onMount } from 'svelte'
  import type { User } from '../lib/api'
  import { itemPath } from '../lib/content'
  import { fetchProgress, type Progress } from '../lib/progress'
  import { CHANGED_EVENT, pending } from '../lib/reviews'
  import { href } from '../lib/router.svelte'
  import { categoryLabel } from '../lib/write'

  let { user }: { user: User } = $props()

  let p = $state<Progress | null>(null)
  let unsynced = $state(0)
  $effect(() => {
    const id = user.id
    const update = async () => (unsynced = (await pending(id)).length)
    update()
    window.addEventListener(CHANGED_EVENT, update)
    return () => window.removeEventListener(CHANGED_EVENT, update)
  })

  onMount(() => {
    fetchProgress()
      .then((r) => (p = r))
      .catch(() => {}) // the dashboard still works without the numbers
  })

  const actions = [
    { path: '/write', title: 'Write', text: 'Get a text corrected and learn from each mistake.' },
    { path: '/lookup', title: 'Lookup', text: 'Look up a word or phrase, English ⇄ Spanish.' },
    { path: '/ask', title: 'Ask', text: 'Ask a grammar question or compare two words.' },
    { path: '/learn', title: 'Learn', text: 'Grammar topics, phrasal verbs and confusing words, ready to study.' },
    { path: '/progress', title: 'Progress', text: 'Your streak, recurring mistakes and vocabulary.' },
    { path: '/mistakes', title: 'Mistake log', text: 'Every mistake from your texts, by category.' },
    { path: '/deck', title: 'My deck', text: 'The cards you are learning: add, edit or pause them.' },
    { path: '/history', title: 'History', text: 'Everything you wrote, looked up or asked, searchable.' },
  ]
  const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`
</script>

<h1 class="text-2xl font-semibold">Hi, {user.display_name}</h1>
<p class="mt-1 text-slate-500">
  Level {user.cefr_level} · explanations in {user.explain_lang === 'es' ? 'Spanish' : 'English'}
</p>

<a
  href={href('/review')}
  class="mt-6 flex items-center gap-4 rounded-xl p-4 shadow-sm ring-1 transition {p?.cards.due_now
    ? 'bg-indigo-600 text-white ring-indigo-600 hover:bg-indigo-700'
    : 'bg-white ring-slate-200 hover:ring-indigo-300'}"
>
  <div class="flex-1">
    <h2 class="font-medium {p?.cards.due_now ? '' : 'text-indigo-700'}">Review</h2>
    <p class="mt-0.5 text-sm {p?.cards.due_now ? 'text-indigo-100' : 'text-slate-600'}">
      {#if !p}
        Practise the cards that are due.
      {:else if p.cards.due_now}
        {plural(p.cards.due_now, 'card')} due now{p.cards.due_today > p.cards.due_now
          ? `, ${p.cards.due_today} by tonight`
          : ''}.
      {:else if p.cards.total}
        All done for now{p.cards.due_today ? `; ${p.cards.due_today} more later today` : ''}.
      {:else}
        Add cards from Lookup, Ask or your mistakes to start reviewing.
      {/if}
      {#if unsynced}<span class="block text-xs">{unsynced} answers waiting to sync.</span>{/if}
    </p>
  </div>
  {#if p}
    <div class="text-right">
      <p class="text-2xl font-semibold">{p.reviews.streak}</p>
      <p class="text-xs {p.cards.due_now ? 'text-indigo-100' : 'text-slate-500'}">
        day streak{p.reviews.streak && !p.reviews.today ? ' · review today to keep it' : ''}
      </p>
    </div>
  {/if}
</a>

{#if p?.focus.length}
  <section class="mt-4 rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
    <h2 class="text-sm font-medium text-slate-500">Focus on</h2>
    <ul class="mt-2 flex flex-wrap gap-2">
      {#each p.focus as f (f.category)}
        <li>
          <a
            href={href(f.topic ? itemPath(f.topic) : `/mistakes?category=${f.category}`)}
            class="inline-block rounded-full bg-amber-50 px-3 py-1 text-sm text-amber-900 ring-1 ring-amber-200 hover:bg-amber-100"
            >{categoryLabel(f.category)} <span class="text-amber-700">· {f.recent + f.previous}</span></a
          >
        </li>
      {/each}
    </ul>
  </section>
{/if}

<div class="mt-4 grid gap-3 sm:grid-cols-2">
  {#each actions as a (a.path)}
    <a
      href={href(a.path)}
      class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200 transition hover:ring-indigo-300"
    >
      <h2 class="font-medium text-indigo-700">{a.title}</h2>
      <p class="mt-1 text-sm text-slate-600">{a.text}</p>
    </a>
  {/each}
</div>
