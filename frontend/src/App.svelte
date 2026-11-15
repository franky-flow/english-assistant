<script lang="ts">
  import { onMount } from 'svelte'
  import Nav from './lib/Nav.svelte'
  import { route } from './lib/router.svelte'
  import { loadSession, session } from './lib/session.svelte'
  import AdminLLM from './routes/AdminLLM.svelte'
  import ComingSoon from './routes/ComingSoon.svelte'
  import Home from './routes/Home.svelte'
  import Login from './routes/Login.svelte'
  import Mistakes from './routes/Mistakes.svelte'
  import Settings from './routes/Settings.svelte'
  import Write from './routes/Write.svelte'

  onMount(loadSession)

  const upcoming: Record<string, { title: string; phase: number; blurb: string }> = {
    '/lookup': { title: 'Lookup', phase: 3, blurb: 'Words and phrases in both directions, with examples and false friends.' },
    '/ask': { title: 'Ask', phase: 3, blurb: 'Grammar questions and word comparisons such as make vs do.' },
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
      {:else if route.path === '/mistakes'}
        <Mistakes />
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
