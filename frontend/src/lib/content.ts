// Pre-generated content (backend: app/content/).

import { api } from './api'
import type { Card, CardCreated } from './cards'

export type ContentKind = 'grammar' | 'phrasal_verb' | 'confusable'

export const KIND_LABELS: Record<ContentKind, string> = {
  grammar: 'Grammar',
  phrasal_verb: 'Phrasal verbs',
  confusable: 'Confusing words',
}

export const LEVELS = ['A2', 'B1', 'B2', 'C1'] as const

export interface ItemSummary {
  kind: ContentKind
  key: string
  level: string
  title: string
  summary: string
  categories: string[]
  in_deck: number
}

export interface ContentList {
  counts: Record<string, number>
  items: ItemSummary[]
}

export interface Example {
  en: string
  es: string
}

export interface CommonMistake {
  wrong: string
  right: string
  why: string
}

export interface PhrasalVerbData {
  spanish: string[]
  meanings: {
    definition: string
    spanish: string
    pattern: string
    separable: boolean
    example: string
    example_es: string
  }[]
  formal: string | null
  note_es: string | null
}

export interface ExplainedData {
  summary: string
  explanation_md: string
  examples: (Example & { word?: string })[]
  common_mistakes: CommonMistake[]
  practice: { front: string; back: string }[]
}

export interface ItemDetail {
  kind: ContentKind
  key: string
  level: string
  title: string
  categories: string[]
  words: string[]
  spanish: string | null
  lang: string | null
  data: PhrasalVerbData | ExplainedData
  in_deck: number
}

export interface TopicRef {
  kind: ContentKind
  key: string
  title: string
}

export const itemPath = (t: { kind: ContentKind; key: string }) =>
  `/learn/item?kind=${t.kind}&key=${encodeURIComponent(t.key)}`

export function fetchList(kind: ContentKind, params: { level?: string | null; q?: string }) {
  const qs = new URLSearchParams()
  if (params.level) qs.set('level', params.level)
  if (params.q?.trim()) qs.set('q', params.q.trim())
  return api<ContentList>(`/content/${kind}${qs.size ? `?${qs}` : ''}`)
}

export const fetchItem = (kind: string, key: string) =>
  api<ItemDetail>(`/content/${kind}/${encodeURIComponent(key)}`)

export const searchContent = (q: string, limit = 3) =>
  api<ItemSummary[]>(`/content/search?q=${encodeURIComponent(q)}&limit=${limit}`)

/** For CardButton: adds the item's cards (one for a phrasal verb, the practice cards otherwise). */
export async function addItemCards(kind: string, key: string): Promise<CardCreated> {
  const r = await api<{ created: number; existing: number; cards: Card[] }>(
    `/content/${kind}/${encodeURIComponent(key)}/cards`,
    { method: 'POST' },
  )
  return { card: r.cards[0], created: r.created > 0 }
}
