<script lang="ts">
  import CardButton from './CardButton.svelte'
  import { addCard } from './cards'
  import { lookupCard, type LookupResult } from './lookup'

  let { result, entryId = null }: { result: Partial<LookupResult>; entryId?: number | null } = $props()

  const complete = $derived(entryId !== null && !!result.translations?.length)
</script>

<article class="space-y-4 rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
  <header class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
    <h2 class="text-xl font-semibold">{result.headword ?? ''}</h2>
    {#if result.part_of_speech}<span class="text-sm text-slate-500 italic">{result.part_of_speech}</span>{/if}
    {#if result.direction}
      <span class="text-xs text-slate-400">{result.direction === 'en-es' ? 'English → Spanish' : 'Spanish → English'}</span>
    {/if}
    {#if complete}
      <span class="ml-auto"><CardButton create={() => addCard(lookupCard(result as LookupResult, entryId))} /></span>
    {/if}
  </header>

  {#if result.translations?.length}
    <p class="text-lg text-indigo-700">{result.translations.join(' · ')}</p>
  {/if}

  {#if result.meanings?.length}
    <ol class="list-decimal space-y-1 pl-5 text-slate-700">
      {#each result.meanings as m, i (i)}
        <li>
          {m.definition}
          {#if m.style && m.style !== 'neutral'}<span class="ml-1 rounded bg-slate-100 px-1.5 text-xs text-slate-600"
              >{m.style}</span
            >{/if}
        </li>
      {/each}
    </ol>
  {/if}

  {#if result.examples?.length}
    <section>
      <h3 class="text-sm font-medium text-slate-500">Examples</h3>
      <ul class="mt-1 space-y-2">
        {#each result.examples as ex, i (i)}
          <li>
            <p>{ex.en}</p>
            {#if ex.es}<p class="text-sm text-slate-500">{ex.es}</p>{/if}
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  {#if result.collocations?.length}
    <section>
      <h3 class="text-sm font-medium text-slate-500">Common combinations</h3>
      <p class="mt-1 flex flex-wrap gap-2">
        {#each result.collocations as c, i (i)}<span class="rounded-full bg-slate-100 px-2.5 py-0.5 text-sm">{c}</span>{/each}
      </p>
    </section>
  {/if}

  {#if result.false_friends?.length}
    <section class="rounded-lg bg-amber-50 p-3 ring-1 ring-amber-200">
      <h3 class="text-sm font-medium text-amber-900">False friends</h3>
      <ul class="mt-1 space-y-1 text-sm text-amber-900">
        {#each result.false_friends as ff, i (i)}<li><strong>{ff.word}</strong>: {ff.note}</li>{/each}
      </ul>
    </section>
  {/if}

  {#if result.notes}<p class="text-sm text-slate-600">{result.notes}</p>{/if}
</article>
