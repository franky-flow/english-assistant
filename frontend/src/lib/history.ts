// History (backend: app/history/routes.py).

export type EntryKind = 'write' | 'lookup' | 'ask' | 'translate'

export const KIND_LABELS: Record<EntryKind, string> = {
  write: 'Write',
  lookup: 'Lookup',
  ask: 'Ask',
  translate: 'Translate',
}

export interface EntrySummary {
  id: number
  kind: EntryKind
  input: string
  summary: string
  created_at: string
}

export interface EntryDetail {
  id: number
  kind: EntryKind
  input: string
  output: Record<string, unknown>
  profile: string
  model: string
  cached: boolean
  created_at: string
  extra: Record<string, unknown>
}

/** Where "Redo" goes: the feature page with the same input filled in. */
export function redoPath(kind: EntryKind, input: string): string {
  const key = kind === 'write' ? 'text' : 'q'
  return `/${kind}?${key}=${encodeURIComponent(input)}`
}
