<script lang="ts">
  let { title, phase, blurb }: { title: string; phase: number; blurb: string } = $props()
</script>

<h1 class="text-2xl font-semibold">{title}</h1>
<p class="mt-2 text-slate-600">{blurb}</p>
<p class="mt-4 inline-block rounded-full bg-amber-50 px-3 py-1 text-sm text-amber-800 ring-1 ring-amber-200">
  Coming in phase {phase}
</p>
