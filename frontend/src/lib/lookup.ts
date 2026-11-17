// Lookup (backend: app/lookup/schema.py).

import type { NewCard } from './cards'

export type Direction = 'en-es' | 'es-en'

export interface LookupResult {
  headword: string
  direction: Direction
  translations: string[]
  part_of_speech: string
  meanings: { definition: string; style: 'neutral' | 'formal' | 'informal' | 'slang' }[]
  examples: { en: string; es: string }[]
  collocations: string[]
  false_friends: { word: string; note: string }[]
  notes: string | null
}

/** Vocab card with the English term on the front, whichever way it was looked up. */
export function lookupCard(r: LookupResult, entryId: number | null): NewCard {
  const english = r.direction === 'en-es' ? r.headword : r.translations[0] ?? r.headword
  const spanish = r.direction === 'en-es' ? r.translations.join(', ') : r.headword
  return {
    type: 'vocab',
    front: english,
    back: spanish,
    extra: { part_of_speech: r.part_of_speech, example: r.examples[0] ?? null },
    source_entry_id: entryId,
  }
}
