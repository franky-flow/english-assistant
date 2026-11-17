<script lang="ts">
  import type { MistakeRef } from './cards'
  import DiffView from './DiffView.svelte'
  import ErrorCard from './ErrorCard.svelte'
  import type { DiffOp, FalseFriendNote, WriteResult } from './write'

  let {
    result,
    diff,
    falseFriends = [],
    mistakes = [],
  }: { result: WriteResult; diff: DiffOp[]; falseFriends?: FalseFriendNote[]; mistakes?: MistakeRef[] } = $props()
</script>

<div class="space-y-4">
  <div class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
    <h2 class="text-sm font-medium text-slate-500">Corrected</h2>
    <div class="mt-1"><DiffView ops={diff} /></div>
  </div>

  {#if result.errors.length}
    <ul class="space-y-3">
      {#each result.errors as e, i (i)}<li><ErrorCard error={e} mistake={mistakes[i]} /></li>{/each}
    </ul>
  {:else}
    <p class="rounded-lg bg-emerald-50 p-3 text-emerald-800">No mistakes found.</p>
  {/if}

  <p class="text-slate-700">{result.overall_feedback}</p>

  {#if falseFriends.length}
    <div class="rounded-xl bg-amber-50 p-4 ring-1 ring-amber-200">
      <h2 class="text-sm font-medium text-amber-900">Watch out: possible false friends</h2>
      <ul class="mt-2 space-y-1 text-sm text-amber-900">
        {#each falseFriends as ff (ff.word)}
          <li>
            <strong>{ff.word}</strong> = {ff.means}. For <em>{ff.trap}</em>, say <strong>{ff.instead}</strong>.
          </li>
        {/each}
      </ul>
    </div>
  {/if}
</div>
