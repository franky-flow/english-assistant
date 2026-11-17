<script lang="ts">
  import { onMount } from 'svelte'
  import Nav from './lib/Nav.svelte'
  import { route } from './lib/router.svelte'
  import { loadSession, session } from './lib/session.svelte'
  import AdminLLM from './routes/AdminLLM.svelte'
  import Ask from './routes/Ask.svelte'
  import ComingSoon from './routes/ComingSoon.svelte'
  import Deck from './routes/Deck.svelte'
  import Entry from './routes/Entry.svelte'
  import History from './routes/History.svelte'
  import Home from './routes/Home.svelte'
  import Login from './routes/Login.svelte'
  import Lookup from './routes/Lookup.svelte'
  import Mistakes from './routes/Mistakes.svelte'
  import Settings from './routes/Settings.svelte'
  import Write from './routes/Write.svelte'

  onMount(loadSession)

  const upcoming: Record<string, { title: string; phase: number; blurb: string }> = {
    '/review': { title: 'Review', phase: 4, blurb: 'Spaced-repetition review of your words and past mistakes.' },
    '/progress': { title: 'Progress', phase: 4, blurb: 'Your recurring mistakes and what to focus on next.' },
  }
</script>

{#if session.loading}
  <div class="grid min-h-dvh place-items-center text-slate-400">Loading…</div>
{:else if !session.user}
  <Login />
{:else}
  <div class="min-h-dvh pb-20 md:pb-0">
    <Nav user={session.user} />
    <main class="mx-auto max-w-3xl px-4 py-6">
      {#if route.path === '/'}
        <Home user={session.user} />
      {:else if route.path === '/write'}
        <Write user={session.user} />
      {:else if route.path === '/lookup'}
        <Lookup user={session.user} />
      {:else if route.path === '/ask'}
        <Ask user={session.user} />
      {:else if route.path === '/mistakes'}
        <Mistakes />
      {:else if route.path === '/history'}
        <History />
      {:else if route.path === '/history/entry'}
        <Entry />
      {:else if route.path === '/deck'}
        <Deck />
      {:else if route.path === '/settings'}
        <Settings user={session.user} />
      {:else if route.path === '/admin/llm' && session.user.is_admin}
        <AdminLLM />
      {:else if upcoming[route.path]}
        <ComingSoon {...upcoming[route.path]} />
      {:else}
        <p class="text-slate-500">Page not found.</p>
      {/if}
    </main>
  </div>
{/if}
