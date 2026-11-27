<script lang="ts">
  import type { User } from './api'
  import { href, route } from './router.svelte'

  let { user }: { user: User } = $props()

  const items = [
    { path: '/', label: 'Home', icon: '⌂' },
    { path: '/write', label: 'Write', icon: '✎' },
    { path: '/lookup', label: 'Lookup', icon: '⌕' },
    { path: '/ask', label: 'Ask', icon: '?' },
    { path: '/review', label: 'Review', icon: '↻' },
  ]
  // Desktop only; on mobile these are reached from Home.
  const extra = [
    { path: '/learn', label: 'Learn' },
    { path: '/deck', label: 'Deck' },
    { path: '/history', label: 'History' },
    { path: '/progress', label: 'Progress' },
  ]
</script>

<!-- Desktop: top bar -->
<header class="sticky top-0 z-10 hidden border-b border-slate-200 bg-white/90 backdrop-blur md:block">
  <div class="mx-auto flex max-w-3xl items-center gap-1 px-4 py-2">
    <a href={href('/')} class="mr-3 shrink-0 font-semibold whitespace-nowrap text-indigo-600">English Assistant</a>
    {#each items.slice(1) as item (item.path)}
      <a
        href={href(item.path)}
        class="rounded-md px-2.5 py-1.5 text-sm {route.path === item.path
          ? 'bg-indigo-50 font-medium text-indigo-700'
          : 'text-slate-600 hover:bg-slate-100'}">{item.label}</a
      >
    {/each}
    {#each extra as item (item.path)}
      <a
        href={href(item.path)}
        class="rounded-md px-2.5 py-1.5 text-sm {route.path.startsWith(item.path)
          ? 'bg-indigo-50 font-medium text-indigo-700'
          : 'text-slate-600 hover:bg-slate-100'}">{item.label}</a
      >
    {/each}
    {#if user.is_admin}
      <a
        href={href('/admin')}
        class="ml-auto rounded-md px-2.5 py-1.5 text-sm {route.path.startsWith('/admin')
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
<nav
  class="fixed inset-x-0 bottom-0 z-10 grid grid-cols-5 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden"
>
  {#each items as item (item.path)}
    <a
      href={href(item.path)}
      class="flex flex-col items-center gap-0.5 py-2 text-xs {route.path === item.path
        ? 'text-indigo-600'
        : 'text-slate-500'}"
    >
      <span class="text-lg leading-none" aria-hidden="true">{item.icon}</span>{item.label}
    </a>
  {/each}
</nav>
