<script lang="ts">
  import CardButton from './CardButton.svelte'
  import { addCard } from './cards'
  import { CARD_MAX, translateCard, type TranslateResult } from './translate'

  let {
    result,
    source,
    entryId = null,
  }: { result: Partial<TranslateResult>; source: string; entryId?: number | null } = $props()

  const complete = $derived(entryId !== null && !!result.translation)
  const cardable = $derived(complete && source.length <= CARD_MAX && (result.translation?.length ?? 0) <= CARD_MAX)
  let copied = $state(false)

  async function copy() {
    await navigator.clipboard.writeText(result.translation ?? '')
    copied = true
    setTimeout(() => (copied = false), 1500)
  }
</script>

<article class="space-y-4 rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
  <div>
    {#if result.direction}
      <p class="text-xs text-slate-400">{result.direction === 'es-en' ? 'Spanish → English' : 'English → Spanish'}</p>
    {/if}
    <p class="mt-1 text-lg leading-relaxed whitespace-pre-line text-indigo-800">{result.translation ?? ''}</p>
    {#if complete}
      <div class="mt-3 flex flex-wrap items-center gap-3">
        <button
          onclick={copy}
          class="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-200"
          >{copied ? 'Copied' : 'Copy'}</button
        >
        {#if cardable}
          <CardButton create={() => addCard(translateCard(result as TranslateResult, source, entryId))} />
        {/if}
      </div>
    {/if}
  </div>

  {#if result.alternatives?.length}
    <section>
      <h3 class="text-sm font-medium text-slate-500">Other ways to say it</h3>
      <ul class="mt-1 space-y-2">
        {#each result.alternatives as a, i (i)}
          <li>
            <p class="whitespace-pre-line">{a.text}</p>
            {#if a.note}<p class="text-sm text-slate-500">{a.note}</p>{/if}
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  {#if result.notes?.length}
    <section class="rounded-lg bg-amber-50 p-3 ring-1 ring-amber-200">
      <h3 class="text-sm font-medium text-amber-900">Notes</h3>
      <ul class="mt-1 list-disc space-y-1 pl-5 text-sm text-amber-900">
        {#each result.notes as n, i (i)}<li>{n}</li>{/each}
      </ul>
    </section>
  {/if}
</article>
