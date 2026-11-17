// Review cards (backend: app/cards/). Scheduling arrives in phase 4.

import { api } from './api'

export type CardType = 'vocab' | 'cloze' | 'phrasal_verb' | 'grammar'

export const CARD_TYPE_LABELS: Record<CardType, string> = {
  vocab: 'Vocabulary',
  cloze: 'From mistakes',
  phrasal_verb: 'Phrasal verbs',
  grammar: 'Grammar',
}

export interface Card {
  id: number
  type: CardType
  front: string
  back: string
  extra: Record<string, unknown>
  source_entry_id: number | null
  source_mistake_id: number | null
  due: string
  state: number
  reps: number
  suspended: boolean
  created_at: string
}

export interface CardCreated {
  card: Card
  created: boolean
}

export interface NewCard {
  type?: CardType
  front: string
  back: string
  extra?: Record<string, unknown>
  source_entry_id?: number | null
}

export const addCard = (c: NewCard) => api<CardCreated>('/cards', { method: 'POST', json: c })

export const cardFromMistake = (mistakeId: number) =>
  api<CardCreated>(`/cards/from-mistake/${mistakeId}`, { method: 'POST' })

/** Mistake ids saved for a Write answer, aligned with `result.errors`. */
export interface MistakeRef {
  id: number
  card_id: number | null
}
