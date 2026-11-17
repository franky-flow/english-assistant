<script lang="ts">
  import type { DoneMeta } from './sse'
  import { FALLBACK_TEXT } from './task.svelte'

  let { meta, elapsed }: { meta: DoneMeta; elapsed: number } = $props()
</script>

{#if meta.fallback_reason}
  <p class="text-xs text-amber-700">{FALLBACK_TEXT[meta.fallback_reason] ?? meta.fallback_reason}</p>
{/if}
<p class="text-xs text-slate-400">
  {meta.cached ? 'Instant (seen before)' : `${elapsed.toFixed(0)} s`} · {meta.profile === 'cloud' ? 'cloud' : 'local'} model
</p>
