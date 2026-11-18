// Progress summary (backend: app/progress/routes.py).

import { api } from './api'
import type { TopicRef } from './content'

export interface Focus {
  category: string
  recent: number
  previous: number
  trend: 'up' | 'same' | 'down'
  topic: TopicRef | null // a ready-made page about it
}

export interface Progress {
  cards: {
    total: number
    active: number
    new: number
    mature: number
    due_now: number
    due_today: number
    words: number
  }
  reviews: {
    streak: number
    today: number
    last_30: { day: string; count: number }[]
  }
  focus: Focus[]
  improving: Focus[]
  mistakes_weekly: { week: string; counts: Record<string, number> }[]
  words_weekly: { week: string; total: number }[]
}

export const fetchProgress = () =>
  api<Progress>(`/progress/summary?tz=${encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone)}`)

// Sequential blue ramp (light → dark), from the dataviz reference palette.
export const BLUE = ['#cde2fb', '#9ec5f4', '#6da7ec', '#3987e5', '#256abf', '#184f95', '#0d366b']

/** Heatmap cell colours for a value in 1..max (0 is drawn as an empty cell by the caller). */
export function cellStyle(v: number, max: number): string {
  const i = Math.min(BLUE.length - 1, Math.floor(((v - 1) / Math.max(1, max)) * BLUE.length))
  return `background: ${BLUE[i]}; color: ${i >= 3 ? '#fff' : '#1e293b'}` // ink that stays readable on the step
}

/** Dates from the API are plain YYYY-MM-DD in the user's zone: parse them as local dates. */
export function localDate(d: string): Date {
  const [y, m, day] = d.split('-').map(Number)
  return new Date(y, m - 1, day)
}

export const focusQuestion = (label: string) =>
  `What are the most common ${label.toLowerCase()} mistakes Spanish speakers make?`
