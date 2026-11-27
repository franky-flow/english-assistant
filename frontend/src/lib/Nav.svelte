<script lang="ts">
  import { api, type User } from './api'
  import { CHANGED_EVENT } from './reviews'
  import Icon from './Icon.svelte'
  import { href, route } from './router.svelte'
  import { IMPROVE, shortcutLabel, TOOLS } from './tools'

  let { user }: { user: User } = $props()

  // Review lives under Improve, so its tab shows how many cards are due.
  let due = $state(0)
  async function refreshDue() {
    try {
      due = (await api<{ total_due: number }>('/reviews/due?limit=1')).total_due
    } catch {
      // offline: keep the last count
    }
  }
  $effect(() => {
    void route.path // recount on every page change (cheap: one indexed count)
    refreshDue()
  })
  $effect(() => {
    window.addEventListener(CHANGED_EVENT, refreshDue)
    return () => window.removeEventListener(CHANGED_EVENT, refreshDue)
  })
  const badge = (n: number) => (n > 99 ? '99+' : String(n))

  // Everything for learning over time lives under Improve.
  const improve = [
    { path: '/improve', label: 'Overview' },
    { path: '/review', label: 'Review' },
    { path: '/learn', label: 'Learn' },
    { path: '/deck', label: 'Deck' },
    { path: '/progress', label: 'Progress' },
    { path: '/mistakes', label: 'Mistakes' },
    { path: '/history', label: 'History' },
  ]
  const under = (p: string) => route.path === p || route.path.startsWith(`${p}/`)
  const inImprove = $derived(improve.some((i) => under(i.path)))
  const items = [...TOOLS, IMPROVE]
  const active = (p: string) => (p === '/improve' ? inImprove : under(p))
</script>

<!-- Desktop: top bar -->
<header class="sticky top-0 z-10 hidden border-b border-slate-200 bg-white/90 backdrop-blur md:block">
  <div class="mx-auto flex max-w-4xl items-center gap-1 px-4 py-2">
    <a href={href('/')} class="mr-3 shrink-0 font-semibold whitespace-nowrap text-indigo-600">English Assistant</a>
    {#each items as item (item.path)}
      <a
        href={href(item.path)}
        title="{item.label}: {item.blurb.toLowerCase()} ({shortcutLabel(item.key)})"
        class="flex items-center gap-1.5 rounded-lg py-1 pr-2 pl-1 text-sm ring-1 {active(item.path)
          ? `${item.active} font-medium`
          : 'text-slate-600 ring-transparent hover:bg-slate-100'}"
      >
        <span class="grid size-7 place-items-center rounded-md {item.chip}"><Icon name={item.icon} /></span>
        {item.label}
        {#if item.path === '/improve' && due}<span
            class="rounded-full bg-indigo-600 px-1.5 py-0.5 text-[10px] font-medium text-white"
            aria-label="{due} cards due">{badge(due)}</span
          >{/if}
        <kbd class="hidden font-sans text-[10px] text-slate-400 lg:inline"
          >{shortcutLabel(item.key)}</kbd
        >
      </a>
    {/each}
    {#if user.is_admin}
      <a
        href={href('/admin')}
        class="ml-auto rounded-md px-2.5 py-1.5 text-sm {under('/admin')
          ? 'bg-indigo-50 font-medium text-indigo-700'
          : 'text-slate-600 hover:bg-slate-100'}">Admin</a
      >
    {/if}
    <a
      href={href('/settings')}
      class="{user.is_admin ? '' : 'ml-auto'} rounded-md px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100"
      >{user.display_name}</a
    >
  </div>
</header>

<!-- Mobile: title bar + bottom tab bar -->
<header class="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 md:hidden">
  <a href={href('/')} class="font-semibold text-indigo-600">English Assistant</a>
  <span class="flex gap-4 text-sm text-slate-600">
    {#if user.is_admin}<a href={href('/admin')}>Admin</a>{/if}
    <a href={href('/settings')}>{user.display_name}</a>
  </span>
</header>

<!-- Improve sub-sections, on every Improve page -->
{#if inImprove}
  <nav class="border-b border-slate-200 bg-slate-50" aria-label="Improve">
    <div class="mx-auto flex max-w-3xl gap-1 overflow-x-auto px-4 py-1.5">
      {#each improve as item (item.path)}
        <a
          href={href(item.path)}
          class="shrink-0 rounded-full px-3 py-1 text-sm {under(item.path)
            ? 'bg-indigo-600 text-white'
            : 'text-slate-600 hover:bg-slate-200'}"
          >{item.label}{#if item.path === '/review' && due}&nbsp;· {badge(due)}{/if}</a
        >
      {/each}
    </div>
  </nav>
{/if}

<nav
  class="fixed inset-x-0 bottom-0 z-10 grid grid-cols-5 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden"
>
  {#each items as item (item.path)}
    <a
      href={href(item.path)}
      class="flex flex-col items-center gap-0.5 py-1.5 text-[11px] {active(item.path)
        ? 'font-medium text-slate-900'
        : 'text-slate-500'}"
    >
      <span
        class="relative grid h-7 w-11 place-items-center rounded-full {active(item.path) ? item.chip : item.fg}"
        aria-hidden="true"
        ><Icon name={item.icon} class="size-5" />{#if item.path === '/improve' && due}<span
            class="absolute -top-1 right-0 rounded-full bg-indigo-600 px-1 text-[10px] leading-4 font-medium text-white"
            >{badge(due)}</span
          >{/if}</span
      >{item.label}{#if item.path === '/improve' && due}<span class="sr-only">, {due} cards due</span>{/if}
    </a>
  {/each}
</nav>
