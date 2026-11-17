<script lang="ts">
  // Single-series column chart: one hue, 4px rounded tops, square baseline, 2px gaps, hover/tap readout.
  let {
    data,
    label,
    color = '#2a78d6',
    height = 96,
  }: { data: { key: string; value: number; tip: string }[]; label: string; color?: string; height?: number } =
    $props()

  let active = $state<number | null>(null)
  const max = $derived(Math.max(1, ...data.map((d) => d.value)))
  const peak = $derived(data.findIndex((d) => d.value === max))
</script>

<figure>
  <p class="h-5 text-xs text-slate-600" aria-live="polite">
    {active !== null ? data[active].tip : ''}
  </p>
  <div
    class="relative flex items-end gap-[2px] border-b border-slate-300"
    style="height: {height}px"
    role="group"
    aria-label={label}
    onpointerleave={() => (active = null)}
  >
    {#each data as d, i (d.key)}
      <button
        type="button"
        aria-label={d.tip}
        class="group relative flex h-full min-w-0 flex-1 items-end justify-center focus:outline-none"
        onpointerenter={() => (active = i)}
        onfocus={() => (active = i)}
        onclick={() => (active = i)}
      >
        {#if d.value > 0}
          <span
            class="block w-full max-w-6 rounded-t ring-slate-400 group-hover:opacity-80 group-focus-visible:ring-2"
            style="height: {(d.value / max) * (height - 16)}px; background: {color}"
          ></span>
        {/if}
        {#if d.value > 0 && (i === peak || i === data.length - 1)}
          <span
            class="pointer-events-none absolute text-[10px] text-slate-600"
            style="bottom: {(d.value / max) * (height - 16) + 2}px">{d.value}</span
          >
        {/if}
      </button>
    {/each}
  </div>
</figure>
