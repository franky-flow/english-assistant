// Translate (backend: app/translate/schema.py).

import type { NewCard } from './cards'
import type { Direction } from './lookup'

export interface TranslateResult {
  direction: Direction
  translation: string
  alternatives: { text: string; note: string }[]
  notes: string[]
}

/** Short texts make good cards: English on the front, whichever way it was translated. */
export const CARD_MAX = 160

export function translateCard(r: TranslateResult, source: string, entryId: number | null): NewCard {
  const [english, spanish] = r.direction === 'es-en' ? [r.translation, source] : [source, r.translation]
  return { type: 'vocab', front: english, back: spanish, source_entry_id: entryId }
}
