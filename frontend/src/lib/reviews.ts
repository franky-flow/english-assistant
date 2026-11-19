// Spaced-repetition review (backend: app/reviews/). Works offline: see "offline storage" below.

import { del, get, set, update } from 'idb-keyval'
import { api, ApiError } from './api'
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

// --- offline storage (IndexedDB) ------------------------------------------------------------------
// Ratings are queued on the device and sent as batches, and the cards due in the next 24 h are kept
// there too, so a review session works without a connection. One store entry per user: family
// members may share a device.

const pendingKey = (userId: number) => `pendingReviews.${userId}`
const dueKey = (userId: number) => `dueCards.${userId}`
const LEGACY_KEY = (userId: number) => `ea.pendingReviews.${userId}` // phase 4 kept the queue in localStorage
export const CHANGED_EVENT = 'ea:reviews-changed'
const AHEAD_MS = 24 * 3600 * 1000

async function migrate(userId: number) {
  const legacy = localStorage.getItem(LEGACY_KEY(userId))
  if (!legacy) return
  const items = JSON.parse(legacy) as PendingReview[]
  await update<PendingReview[]>(pendingKey(userId), (cur) => [...(cur ?? []), ...items])
  localStorage.removeItem(LEGACY_KEY(userId))
}

export async function pending(userId: number): Promise<PendingReview[]> {
  await migrate(userId)
  return (await get<PendingReview[]>(pendingKey(userId))) ?? []
}

export async function enqueue(userId: number, r: PendingReview) {
  await update<PendingReview[]>(pendingKey(userId), (cur) => [...(cur ?? []), r])
  window.dispatchEvent(new Event(CHANGED_EVENT))
}

/** Send every queued rating. Returns null if the server can't be reached (they stay queued). */
export async function flush(userId: number): Promise<BatchOut | null> {
  const items = await pending(userId)
  if (!items.length) return { applied: [], duplicate: [], rejected: [], cards: [] }
  let out: BatchOut
  try {
    out = await api<BatchOut>('/reviews/batch', { method: 'POST', json: { reviews: items } })
  } catch {
    return null
  }
  const done = new Set([...out.applied, ...out.duplicate, ...out.rejected.map((r) => r.client_id)])
  // update() is atomic: ratings added while the batch was in flight are kept.
  await update<PendingReview[]>(pendingKey(userId), (cur) => (cur ?? []).filter((r) => !done.has(r.client_id)))
  window.dispatchEvent(new Event(CHANGED_EVENT))
  return out
}

export interface DueSession {
  cards: ReviewCard[] // due now, minus cards already rated on this device and not yet synced
  nextDue: string | null
  offline: boolean // true: from the copy saved on this device
  savedAt: string | null
}

/** Due cards from the server (saving the next 24 h on the device), or the saved copy when offline. */
export async function loadDue(userId: number): Promise<DueSession> {
  const now = Date.now()
  let cards: ReviewCard[]
  let serverNext: string | null = null
  let offline = false
  let savedAt: string | null = null
  try {
    const until = new Date(now + AHEAD_MS).toISOString()
    const r = await api<DueOut>(`/reviews/due?until=${encodeURIComponent(until)}&limit=500`)
    cards = r.cards
    serverNext = r.next_due
    savedAt = new Date(now).toISOString()
    await set(dueKey(userId), { savedAt, cards, next_due: r.next_due })
  } catch (e) {
    if (e instanceof ApiError) throw e // the server answered: a real error, not "offline"
    const saved = await get<{ savedAt: string; cards: ReviewCard[]; next_due: string | null }>(dueKey(userId))
    if (!saved) throw new Error('No connection, and no cards saved on this device yet.')
    cards = saved.cards
    serverNext = saved.next_due
    savedAt = saved.savedAt
    offline = true
  }
  const rated = new Set((await pending(userId)).map((p) => p.card_id))
  const open = cards.filter((c) => !rated.has(c.id))
  const later = open.filter((c) => new Date(c.due).getTime() > now).map((c) => c.due)
  return {
    cards: open.filter((c) => new Date(c.due).getTime() <= now),
    nextDue: later.sort()[0] ?? serverNext,
    offline,
    savedAt,
  }
}

/** Forget this user's data on the device (logout). */
export async function clearDevice(userId: number) {
  await del(pendingKey(userId))
  await del(dueKey(userId))
}

/** Background sync for queued ratings: now, when the browser comes back online, and every 30 s. */
export function startReviewSync(userId: number): () => void {
  let busy = false
  const run = async () => {
    if (busy) return
    busy = true
    try {
      if ((await pending(userId)).length) await flush(userId)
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
