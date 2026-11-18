<script lang="ts">
  import { renderMarkdown, type AskResult } from './ask'
  import CardButton from './CardButton.svelte'
  import { addCard } from './cards'
  import { itemPath, searchContent } from './content'
  import { href } from './router.svelte'

  let { result, entryId = null }: { result: Partial<AskResult>; entryId?: number | null } = $props()

  const html = $derived(renderMarkdown(result.answer_md ?? ''))

  // Final answers only (entryId is set): link related topics to a ready-made page when one exists.
  let pageFor = $state<Record<string, string>>({})
  $effect(() => {
    const topics = entryId !== null ? (result.related_topics ?? []) : []
    pageFor = {}
    for (const t of topics) {
      searchContent(t, 1)
        .then((r) => r[0] && (pageFor = { ...pageFor, [t]: itemPath(r[0]) }))
        .catch(() => {})
    }
  })
</script>

<article class="space-y-4 rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
  <div class="prose-answer">{@html html}</div>

  {#if result.examples?.length}
    <section>
      <h3 class="text-sm font-medium text-slate-500">Examples</h3>
      <ul class="mt-1 list-disc space-y-1 pl-5">
        {#each result.examples as ex, i (i)}<li>{ex}</li>{/each}
      </ul>
    </section>
  {/if}

  {#if result.suggested_cards?.length}
    <section>
      <h3 class="text-sm font-medium text-slate-500">Cards to remember it</h3>
      <ul class="mt-2 space-y-2">
        {#each result.suggested_cards as c, i (i)}
          <li class="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg bg-slate-50 p-3">
            <span class="font-medium">{c.front}</span>
            <span class="text-slate-400" aria-hidden="true">→</span>
            <span class="text-slate-700">{c.back}</span>
            {#if entryId !== null && c.front && c.back}
              <span class="ml-auto">
                <CardButton
                  create={() => addCard({ type: 'grammar', front: c.front, back: c.back, source_entry_id: entryId })}
                />
              </span>
            {/if}
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  {#if result.related_topics?.length}
    <p class="text-sm text-slate-500">
      Related:
      {#each result.related_topics as t, i (i)}
        <a href={href(pageFor[t] ?? `/ask?q=${encodeURIComponent(t)}`)} class="text-indigo-600 hover:underline">{t}</a
        >{i < result.related_topics.length - 1 ? ', ' : ''}
      {/each}
    </p>
  {/if}
</article>
