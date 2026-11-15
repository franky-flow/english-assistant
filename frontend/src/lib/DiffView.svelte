<script lang="ts">
  import type { DiffOp } from './write'

  let { ops }: { ops: DiffOp[] } = $props()
</script>

<p class="leading-relaxed break-words whitespace-pre-wrap">
  {#each ops as o, i (i)}{#if o.op === 'equal'}{o.a}{:else}{#if o.a}<del
          class="rounded-sm bg-rose-100 text-rose-800 decoration-rose-400">{o.a}</del
        >{/if}{#if o.b}<ins class="rounded-sm bg-emerald-100 text-emerald-800 no-underline">{o.b}</ins
        >{/if}{/if}{/each}
</p>
