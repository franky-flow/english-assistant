// Spaced-repetition review (backend: app/reviews/). Ratings are queued in localStorage and sent as
// batches, so a lost connection mid-session doesn't lose answers. Phase 6 moves this to IndexedDB.

import { api } from './api'
import type { Card } from './cards'

export type Rating = 1 | 2 | 3 | 4

export interface ReviewCard extends Card {
  stability: number | null
  lapses: number
  last_review: string | null
  intervals: Record<string, number> // rating → seconds
}

export interface DueOut {
  cards: ReviewCard[]
  total_due: number
  next_due: string | null
}

export interface PendingReview {
  client_id: string
  card_id: number
  rating: Rating
  reviewed_at: string
  duration_ms: number | null
}

export interface BatchOut {
  applied: string[]
  duplicate: string[]
  rejected: { client_id: string; reason: string }[]
  cards: ReviewCard[]
}

export const RATINGS: { value: Rating; label: string; cls: string }[] = [
  {
    value: 1,
    label: 'Again',
    cls: 'bg-rose-50 text-rose-800 ring-rose-200 hover:bg-rose-100',
  },
  {
    value: 2,
    label: 'Hard',
    cls: 'bg-amber-50 text-amber-800 ring-amber-200 hover:bg-amber-100',
  },
  {
    value: 3,
    label: 'Good',
    cls: 'bg-emerald-50 text-emerald-800 ring-emerald-200 hover:bg-emerald-100',
  },
  {
    value: 4,
    label: 'Easy',
    cls: 'bg-sky-50 text-sky-800 ring-sky-200 hover:bg-sky-100',
  },
]

export function formatInterval(sec: number): string {
  const min = sec / 60
  if (min < 1) return '<1 min'
  if (min < 60) return `${Math.round(min)} min`
  const h = min / 60
  if (h < 24) return `${Math.round(h)} h`
  const d = h / 24
  if (d < 30) return `${Math.round(d)} d`
  if (d < 365) return `${Math.round(d / 30)} mo`
  return `${(d / 365).toFixed(1)} y`
}

export const fetchDue = () => api<DueOut>('/reviews/due')

// One queue per user: family members may share a device.
const key = (userId: number) => `ea.pendingReviews.${userId}`

export function pending(userId: number): PendingReview[] {
  try {
    return JSON.parse(localStorage.getItem(key(userId)) ?? '[]') as PendingReview[]
  } catch {
    return []
  }
}

function save(userId: number, items: PendingReview[]) {
  if (items.length) localStorage.setItem(key(userId), JSON.stringify(items))
  else localStorage.removeItem(key(userId))
}

export function enqueue(userId: number, r: PendingReview) {
  save(userId, [...pending(userId), r])
}

/** Send every queued rating. Returns null if the server can't be reached (they stay queued). */
export async function flush(userId: number): Promise<BatchOut | null> {
  const items = pending(userId)
  if (!items.length) return { applied: [], duplicate: [], rejected: [], cards: [] }
  let out: BatchOut
  try {
    out = await api<BatchOut>('/reviews/batch', {
      method: 'POST',
      json: { reviews: items },
    })
  } catch {
    return null
  }
  const done = new Set([...out.applied, ...out.duplicate, ...out.rejected.map((r) => r.client_id)])
  save(
    userId,
    pending(userId).filter((r) => !done.has(r.client_id)),
  )
  return out
}

export const SYNCED_EVENT = 'ea:reviews-synced'

/** Background sync for queued ratings: now, when the browser comes back online, and every 30 s. */
export function startReviewSync(userId: number): () => void {
  let busy = false
  const run = async () => {
    if (busy || !pending(userId).length) return
    busy = true
    try {
      if (await flush(userId)) window.dispatchEvent(new Event(SYNCED_EVENT))
    } finally {
      busy = false
    }
  }
  run()
  const timer = setInterval(run, 30_000)
  window.addEventListener('online', run)
  return () => {
    clearInterval(timer)
    window.removeEventListener('online', run)
  }
}
