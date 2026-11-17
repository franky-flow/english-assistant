<script lang="ts">
  import type { User } from '../lib/api'
  import { href } from '../lib/router.svelte'

  let { user }: { user: User } = $props()

  const actions = [
    { path: '/write', title: 'Write', text: 'Get a text corrected and learn from each mistake.' },
    { path: '/lookup', title: 'Lookup', text: 'Look up a word or phrase, English ⇄ Spanish.' },
    { path: '/ask', title: 'Ask', text: 'Ask a grammar question or compare two words.' },
    { path: '/review', title: 'Review', text: 'Practise the cards that are due today.' },
    { path: '/mistakes', title: 'Mistake log', text: 'Every mistake from your texts, by category.' },
    { path: '/deck', title: 'My deck', text: 'The cards you are learning: add, edit or pause them.' },
    { path: '/history', title: 'History', text: 'Everything you wrote, looked up or asked, searchable.' },
  ]
</script>

<h1 class="text-2xl font-semibold">Hi, {user.display_name}</h1>
<p class="mt-1 text-slate-500">
  Level {user.cefr_level} · explanations in {user.explain_lang === 'es' ? 'Spanish' : 'English'}
</p>

<div class="mt-6 grid gap-3 sm:grid-cols-2">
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
