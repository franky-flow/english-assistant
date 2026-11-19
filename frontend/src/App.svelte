<script lang="ts">
  import { onMount } from 'svelte'
  import Nav from './lib/Nav.svelte'
  import { route } from './lib/router.svelte'
  import { startReviewSync } from './lib/reviews'
  import { loadSession, session } from './lib/session.svelte'
  import Admin from './routes/Admin.svelte'
  import AdminLLM from './routes/AdminLLM.svelte'
  import Ask from './routes/Ask.svelte'
  import Deck from './routes/Deck.svelte'
  import Entry from './routes/Entry.svelte'
  import History from './routes/History.svelte'
  import Home from './routes/Home.svelte'
  import Learn from './routes/Learn.svelte'
  import LearnItem from './routes/LearnItem.svelte'
  import Login from './routes/Login.svelte'
  import Lookup from './routes/Lookup.svelte'
  import Mistakes from './routes/Mistakes.svelte'
  import Progress from './routes/Progress.svelte'
  import Review from './routes/Review.svelte'
  import Settings from './routes/Settings.svelte'
  import Write from './routes/Write.svelte'

  onMount(loadSession)

  // Ratings answered offline are sent from any page, not only from Review.
  $effect(() => {
    const id = session.user?.id
    if (id !== undefined) return startReviewSync(id)
  })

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
      {:else if route.path === '/review'}
        <Review user={session.user} />
      {:else if route.path === '/progress'}
        <Progress />
      {:else if route.path === '/learn'}
        <Learn user={session.user} />
      {:else if route.path === '/learn/item'}
        <LearnItem />
      {:else if route.path === '/deck'}
        <Deck />
      {:else if route.path === '/settings'}
        <Settings user={session.user} />
      {:else if route.path === '/admin' && session.user.is_admin}
        <Admin user={session.user} />
      {:else if route.path === '/admin/llm' && session.user.is_admin}
        <AdminLLM />
      {:else}
        <p class="text-slate-500">Page not found.</p>
      {/if}
    </main>
  </div>
{/if}
