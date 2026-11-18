<script lang="ts">
  import { onMount } from 'svelte'
  import Columns from '../lib/Columns.svelte'
  import { itemPath } from '../lib/content'
  import { cellStyle, fetchProgress, focusQuestion, localDate, type Progress } from '../lib/progress'
  import { href } from '../lib/router.svelte'
  import { categoryLabel } from '../lib/write'

  let p = $state<Progress | null>(null)
  let error = $state('')

  onMount(() => {
    fetchProgress()
      .then((r) => (p = r))
      .catch((e) => (error = (e as Error).message))
  })

  const dayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
  const weekFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' })
  const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`

  const reviewBars = $derived(
    (p?.reviews.last_30 ?? []).map((d) => ({
      key: d.day,
      value: d.count,
      tip: `${dayFmt.format(localDate(d.day))}: ${plural(d.count, 'review')}`,
    })),
  )
  const wordBars = $derived(
    (p?.words_weekly ?? []).map((w) => ({
      key: w.week,
      value: w.total,
      tip: `Week of ${weekFmt.format(localDate(w.week))}: ${plural(w.total, 'word')}`,
    })),
  )
  // Heatmap rows: categories seen in the last 8 weeks, most frequent first.
  const heat = $derived.by(() => {
    const weeks = p?.mistakes_weekly ?? []
    const totals: Record<string, number> = {}
    for (const w of weeks) for (const [c, n] of Object.entries(w.counts)) totals[c] = (totals[c] ?? 0) + n
    const rows = Object.entries(totals)
      .sort((a, b) => b[1] - a[1])
      .map(([c]) => ({ category: c, cells: weeks.map((w) => w.counts[c] ?? 0) }))
    const max = Math.max(0, ...rows.flatMap((r) => r.cells))
    return { weeks, rows, max }
  })
  const trendText = { up: 'more than before', same: 'about the same', down: 'fewer than before' }
</script>

<h1 class="text-2xl font-semibold">Progress</h1>

{#if error}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>
{:else if !p}
  <p class="mt-6 text-slate-400">Loading…</p>
{:else}
  <div class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
    {#each [{ n: p.reviews.streak, label: p.reviews.streak === 1 ? 'day streak' : 'days streak' }, { n: p.cards.due_now, label: 'due now' }, { n: p.cards.mature, label: 'cards learned' }, { n: p.cards.words, label: 'words and phrasal verbs' }] as s (s.label)}
      <div class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
        <p class="text-2xl font-semibold text-slate-800">{s.n}</p>
        <p class="text-xs text-slate-500">{s.label}</p>
      </div>
    {/each}
  </div>
  <p class="mt-2 text-xs text-slate-500">
    “Learned” means you will likely still remember it in three weeks. {plural(p.cards.total, 'card')} in total, {p.cards.new}
    not reviewed yet.
  </p>

  <section class="mt-8">
    <h2 class="font-medium">Focus areas</h2>
    {#if p.focus.length}
      <p class="text-sm text-slate-500">Your most frequent mistakes in the last four weeks.</p>
      <ul class="mt-3 space-y-2">
        {#each p.focus as f (f.category)}
          <li class="flex flex-wrap items-baseline gap-x-3 rounded-lg bg-white p-3 ring-1 ring-slate-200">
            <span class="font-medium">{categoryLabel(f.category)}</span>
            <span class="text-sm text-slate-500"
              >{plural(f.recent, 'mistake')} in the last two weeks, {trendText[f.trend]}</span
            >
            <span class="ml-auto flex gap-3 text-sm">
              {#if f.topic}
                <a href={href(itemPath(f.topic))} class="text-indigo-600 hover:underline">Study it</a>
              {/if}
              <a href={href(`/mistakes?category=${f.category}`)} class="text-indigo-600 hover:underline">See them</a>
              <a
                href={href(`/ask?q=${encodeURIComponent(focusQuestion(categoryLabel(f.category)))}`)}
                class="text-indigo-600 hover:underline">Ask about it</a
              >
            </span>
          </li>
        {/each}
      </ul>
      {#if p.improving.length}
        <p class="mt-3 text-sm text-emerald-700">
          Improving: {p.improving.map((f) => categoryLabel(f.category)).join(', ')}.
        </p>
      {/if}
    {:else}
      <p class="mt-1 text-sm text-slate-500">
        Nothing yet. <a href={href('/write')} class="text-indigo-600 hover:underline">Write a text</a> and your recurring
        mistakes will show up here.
      </p>
    {/if}
  </section>

  <section class="mt-8">
    <h2 class="font-medium">Reviews, last 30 days</h2>
    <Columns data={reviewBars} label="Reviews per day, last 30 days" />
    <div class="mt-1 flex justify-between text-[10px] text-slate-400">
      <span>{dayFmt.format(localDate(p.reviews.last_30[0].day))}</span><span>Today</span>
    </div>
  </section>

  {#if heat.rows.length}
    <section class="mt-8">
      <h2 class="font-medium">Mistakes per week</h2>
      <div class="mt-2 overflow-x-auto">
        <table class="w-full border-separate border-spacing-[2px] text-xs">
          <thead>
            <tr>
              <th class="text-left font-normal text-slate-400"><span class="sr-only">Category</span></th>
              {#each heat.weeks as w (w.week)}
                <th class="min-w-8 font-normal text-slate-400">{weekFmt.format(localDate(w.week))}</th>
              {/each}
            </tr>
          </thead>
          <tbody>
            {#each heat.rows as r (r.category)}
              <tr>
                <th class="pr-2 text-left font-normal whitespace-nowrap text-slate-600">
                  <a href={href(`/mistakes?category=${r.category}`)} class="hover:underline"
                    >{categoryLabel(r.category)}</a
                  >
                </th>
                {#each r.cells as n, i (i)}
                  <td
                    class="h-7 rounded text-center {n ? '' : 'bg-slate-100'}"
                    style={n ? cellStyle(n, heat.max) : ''}
                    title="{categoryLabel(r.category)}, week of {weekFmt.format(localDate(heat.weeks[i].week))}: {plural(
                      n,
                      'mistake',
                    )}">{n || ''}</td
                  >
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </section>
  {/if}

  {#if p.cards.words}
    <section class="mt-8">
      <h2 class="font-medium">Vocabulary in your deck</h2>
      <Columns data={wordBars} label="Words and phrasal verbs in the deck, by week" height={72} />
      <div class="mt-1 flex justify-between text-[10px] text-slate-400">
        <span>{weekFmt.format(localDate(p.words_weekly[0].week))}</span><span>This week</span>
      </div>
    </section>
  {/if}
{/if}
