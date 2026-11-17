<script lang="ts">
  import type { CardCreated } from './cards'

  let {
    create,
    label = 'Add to deck',
    done = false,
  }: { create: () => Promise<CardCreated>; label?: string; done?: boolean } = $props()

  let status = $state<'idle' | 'saving' | 'added' | 'exists' | 'error'>('idle')
  let error = $state('')
  const shown = $derived(done && status === 'idle' ? 'added' : status)

  async function click() {
    status = 'saving'
    try {
      status = (await create()).created ? 'added' : 'exists'
    } catch (e) {
      error = (e as Error).message
      status = 'error'
    }
  }
</script>

{#if shown === 'added'}
  <span class="text-xs font-medium text-emerald-700">✓ In your deck</span>
{:else if shown === 'exists'}
  <span class="text-xs font-medium text-slate-500">Already in your deck</span>
{:else}
  <button
    onclick={click}
    disabled={shown === 'saving'}
    class="rounded-md bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
    >{shown === 'saving' ? 'Adding…' : label}</button
  >
  {#if shown === 'error'}<span class="ml-2 text-xs text-rose-700">{error}</span>{/if}
{/if}
