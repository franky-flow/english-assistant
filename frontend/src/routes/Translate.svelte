<script lang="ts">
  import { onDestroy, onMount, untrack } from 'svelte'
  import type { Mode, User } from '../lib/api'
  import ModeSelect from '../lib/ModeSelect.svelte'
  import ResultMeta from '../lib/ResultMeta.svelte'
  import { href, route } from '../lib/router.svelte'
  import { StreamTask } from '../lib/task.svelte'
  import ToolHeader from '../lib/ToolHeader.svelte'
  import type { TranslateResult } from '../lib/translate'
  import TranslateView from '../lib/TranslateView.svelte'

  let { user }: { user: User } = $props()

  type Dir = 'auto' | 'es-en' | 'en-es'
  const task = new StreamTask<TranslateResult>()
  let text = $state(untrack(() => route.query.get('q') ?? ''))
  let direction = $state<Dir>('auto')
  let mode = $state<Mode>(untrack(() => user.default_mode))
  let source = $state('')

  // One or two words are better answered by the dictionary.
  const isTerm = $derived(text.trim() !== '' && text.trim().split(/\s+/).length <= 2 && !/[.?!]/.test(text))

  async function submit(e?: SubmitEvent) {
    e?.preventDefault()
    if (task.busy || !text.trim()) return
    source = text.trim()
    await task.run('/translate', { text, direction, mode })
  }

  function flip() {
    if (!task.result) return
    direction = task.result.direction === 'es-en' ? 'en-es' : 'es-en'
    text = source
    submit()
  }

  function onkeydown(e: KeyboardEvent) {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) submit()
  }

  onMount(() => {
    if (text.trim()) submit() // opened from History
  })
  onDestroy(() => task.destroy())
</script>

<ToolHeader path="/translate" />
<p class="mt-3 text-sm text-slate-500">A sentence or a short text, Spanish → English or the other way round.</p>

<form onsubmit={submit} class="mt-4 space-y-3">
  <textarea
    bind:value={text}
    {onkeydown}
    rows="4"
    maxlength="1000"
    disabled={task.busy}
    placeholder="Echo de menos a mi familia. / I'm looking forward to seeing you."
    class="w-full rounded-lg border border-slate-300 px-3 py-2 text-lg focus:border-indigo-500 focus:outline-none"
  ></textarea>
  {#if isTerm && !task.busy}
    <p class="text-sm text-slate-500">
      Just a word? <a href={href(`/lookup?q=${encodeURIComponent(text.trim())}`)} class="text-indigo-600 hover:underline"
        >Look it up</a
      > for meanings, examples and false friends.
    </p>
  {/if}
  <div class="flex flex-wrap items-center gap-3">
    {#if task.busy}
      <button type="button" onclick={() => task.cancel()} class="rounded-lg bg-slate-200 px-4 py-2 font-medium text-slate-700"
        >Cancel</button
      >
    {:else}
      <button disabled={!text.trim()} class="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white disabled:opacity-40"
        >Translate</button
      >
    {/if}
    <select bind:value={direction} disabled={task.busy} class="rounded-lg border border-slate-300 px-3 py-2 text-sm">
      <option value="auto">Detect language</option>
      <option value="es-en">Spanish → English</option>
      <option value="en-es">English → Spanish</option>
    </select>
    <ModeSelect {user} bind:mode disabled={task.busy} />
    <span class="text-sm text-slate-500" aria-live="polite">{task.status('Translating…')}</span>
    <span class="ml-auto hidden text-xs text-slate-400 sm:inline">Ctrl+Enter</span>
  </div>
</form>

{#if task.phase === 'error'}
  <p class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{task.message}</p>
{/if}

{#if task.result && task.meta}
  <section class="mt-6 space-y-3">
    <TranslateView result={task.result} {source} entryId={(task.extra.entry_id as number) ?? null} />
    <div class="flex flex-wrap items-center gap-3">
      <ResultMeta meta={task.meta} elapsed={task.elapsed} />
      <button onclick={flip} class="text-xs text-indigo-600 hover:underline">
        Wrong way? Translate {task.result.direction === 'es-en' ? 'English → Spanish' : 'Spanish → English'}
      </button>
    </div>
  </section>
{:else if task.busy && task.partial.translation}
  <section class="mt-6 opacity-70"><TranslateView result={task.partial} {source} /></section>
{/if}
