<script lang="ts">
  import { onMount } from 'svelte'
  import Nav from './lib/Nav.svelte'
  import { navigate, route } from './lib/router.svelte'
  import { applyUpdate, pwa, startPwa } from './lib/pwa.svelte'
  import { startReviewSync } from './lib/reviews'
  import { shortcutTarget } from './lib/tools'
  import { loadSession, session } from './lib/session.svelte'
  import Admin from './routes/Admin.svelte'
  import AdminLLM from './routes/AdminLLM.svelte'
  import Ask from './routes/Ask.svelte'
  import Deck from './routes/Deck.svelte'
  import Entry from './routes/Entry.svelte'
  import History from './routes/History.svelte'
  import Improve from './routes/Improve.svelte'
  import Learn from './routes/Learn.svelte'
  import LearnItem from './routes/LearnItem.svelte'
  import Login from './routes/Login.svelte'
  import Lookup from './routes/Lookup.svelte'
  import Mistakes from './routes/Mistakes.svelte'
  import Progress from './routes/Progress.svelte'
  import Review from './routes/Review.svelte'
  import Settings from './routes/Settings.svelte'
  import Translate from './routes/Translate.svelte'
  import Write from './routes/Write.svelte'

  onMount(() => {
    startPwa()
    loadSession()
  })

  // Ratings answered offline are sent from any page, not only from Review.
  $effect(() => {
    const id = session.user?.id
    if (id !== undefined) return startReviewSync(id)
  })

  // Alt+1…4: the tools, Alt+5: Improve. The text box gets the focus, ready to type.
  function onkeydown(e: KeyboardEvent) {
    const path = session.user && shortcutTarget(e)
    if (!path) return
    e.preventDefault()
    if (route.path !== path) navigate(path)
    if (path === '/improve') return
    requestAnimationFrame(() =>
      document.querySelector<HTMLElement>('main textarea:not([disabled]), main input:not([type=hidden]):not([disabled])')?.focus(),
    )
  }

  // The app opens on the last tool used: it is a quick assistant first.
  const TOOLS = ['/write', '/lookup', '/ask', '/translate']
  const LAST_TOOL = 'ea.lastTool'
  $effect(() => {
    const path = route.path
    if (TOOLS.includes(path)) localStorage.setItem(LAST_TOOL, path)
    else if (path === '/') {
      const last = localStorage.getItem(LAST_TOOL)
      navigate(last && TOOLS.includes(last) ? last : '/write', true)
    }
  })

</script>

<svelte:window {onkeydown} />

{#if session.loading}
  <div class="grid min-h-dvh place-items-center text-slate-400">Loading…</div>
{:else if !session.user}
  <Login />
{:else}
  <div class="min-h-dvh pb-20 md:pb-0">
    <Nav user={session.user} />
    {#if !pwa.online}
      <p class="bg-amber-50 px-4 py-2 text-center text-sm text-amber-900">
        Offline. Review works with the cards saved on this device; Write, Lookup, Ask and Translate need a connection.
      </p>
    {/if}
    <main class="mx-auto max-w-3xl px-4 py-6">
      {#if route.path === '/'}
        <!-- redirected to the last tool -->
      {:else if route.path === '/improve'}
        <Improve user={session.user} />
      {:else if route.path === '/write'}
        <Write user={session.user} />
      {:else if route.path === '/lookup'}
        <Lookup user={session.user} />
      {:else if route.path === '/ask'}
        <Ask user={session.user} />
      {:else if route.path === '/translate'}
        <Translate user={session.user} />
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

{#if pwa.needRefresh}
  <div
    class="fixed inset-x-4 bottom-20 z-20 mx-auto flex max-w-md items-center gap-3 rounded-xl bg-slate-900 px-4 py-3 text-sm text-white shadow-lg md:bottom-6"
    role="status"
  >
    <span class="flex-1">A new version is available.</span>
    <button onclick={applyUpdate} class="font-medium text-indigo-300">Reload</button>
    <button onclick={() => (pwa.needRefresh = false)} class="text-slate-400" aria-label="Later">Later</button>
  </div>
{/if}
