<script lang="ts">
  import type { Snippet } from 'svelte'
  import Icon from './Icon.svelte'
  import { shortcutLabel, toolFor } from './tools'

  let { path, children }: { path: string; children?: Snippet } = $props()
  const tool = $derived(toolFor(path)!)
</script>

<div class="flex items-center gap-3">
  <span class="grid size-11 shrink-0 place-items-center rounded-xl {tool.chip}"><Icon name={tool.icon} class="size-6" /></span>
  <h1 class="min-w-0 flex-1 text-2xl font-semibold">{tool.label}</h1>
  {#if children}{@render children()}{/if}
  <kbd class="hidden rounded border border-slate-200 bg-white px-1.5 py-0.5 font-sans text-xs text-slate-400 md:inline"
    >{shortcutLabel(tool.key)}</kbd
  >
</div>
