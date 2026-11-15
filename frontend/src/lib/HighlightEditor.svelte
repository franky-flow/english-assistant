<!--
  Textarea with LanguageTool matches underlined. A mirror div behind a transparent textarea draws the
  marks; both share font, padding and wrapping so the underlines line up with the text.
-->
<script lang="ts">
  import type { LTMatch } from './write'

  let {
    value = $bindable(''),
    matches = [],
    disabled = false,
    placeholder = '',
    onsubmit,
  }: {
    value: string
    matches: LTMatch[]
    disabled?: boolean
    placeholder?: string
    onsubmit?: () => void
  } = $props()

  let mirror: HTMLDivElement | undefined = $state()

  type Segment = { text: string; match?: LTMatch }

  const segments = $derived.by(() => {
    const out: Segment[] = []
    let pos = 0
    for (const m of [...matches].sort((a, b) => a.offset - b.offset)) {
      if (m.offset < pos || m.offset + m.length > value.length) continue // stale or overlapping
      if (m.offset > pos) out.push({ text: value.slice(pos, m.offset) })
      out.push({ text: value.slice(m.offset, m.offset + m.length), match: m })
      pos = m.offset + m.length
    }
    out.push({ text: value.slice(pos) + '\n' }) // trailing newline keeps heights equal
    return out
  })

  function syncScroll(e: Event) {
    if (mirror) mirror.scrollTop = (e.target as HTMLTextAreaElement).scrollTop
  }

  function keydown(e: KeyboardEvent) {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault()
      onsubmit?.()
    }
  }
</script>

<div class="relative rounded-xl bg-white shadow-sm ring-1 ring-slate-300 focus-within:ring-2 focus-within:ring-indigo-400">
  <div
    bind:this={mirror}
    aria-hidden="true"
    class="pointer-events-none absolute inset-0 overflow-hidden p-4 text-base leading-relaxed break-words whitespace-pre-wrap text-transparent"
  >
    {#each segments as s, i (i)}{#if s.match}<mark
          class="rounded-sm bg-amber-100 text-transparent underline decoration-amber-500 decoration-wavy decoration-2 underline-offset-4"
          >{s.text}</mark
        >{:else}{s.text}{/if}{/each}
  </div>
  <textarea
    bind:value
    {disabled}
    {placeholder}
    onscroll={syncScroll}
    onkeydown={keydown}
    rows="6"
    spellcheck="false"
    class="relative block min-h-40 w-full resize-y bg-transparent p-4 text-base leading-relaxed outline-none disabled:text-slate-500"
  ></textarea>
</div>
