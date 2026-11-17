<script lang="ts">
  import CardButton from './CardButton.svelte'
  import { cardFromMistake, type MistakeRef } from './cards'
  import { categoryLabel, type WriteError } from './write'

  let { error, mistake }: { error: Partial<WriteError>; mistake?: MistakeRef } = $props()
</script>

<div class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
  <div class="flex flex-wrap items-baseline gap-x-2 gap-y-1">
    {#if error.category}
      <span class="rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700"
        >{categoryLabel(error.category)}</span
      >
    {/if}
    {#if error.original}<del class="text-rose-700">{error.original}</del>{/if}
    {#if error.correction}<span class="text-slate-400" aria-hidden="true">→</span>
      <span class="font-medium text-emerald-700">{error.correction}</span>{/if}
  </div>
  {#if error.explanation}<p class="mt-2 text-sm text-slate-700">{error.explanation}</p>{/if}
  {#if mistake}
    <div class="mt-3">
      <CardButton create={() => cardFromMistake(mistake.id)} label="Practise this" done={mistake.card_id !== null} />
    </div>
  {/if}
</div>
