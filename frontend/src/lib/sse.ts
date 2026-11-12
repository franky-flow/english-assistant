// POST + Server-Sent Events. EventSource only supports GET, so parse the stream from fetch.

import { API_BASE, ApiError } from './api'

export interface DoneMeta {
  profile: 'local' | 'cloud'
  model: string
  cached: boolean
  fallback_reason: string | null
}

export type StreamEvent<T> =
  | { event: 'lt'; data: unknown }
  | { event: 'queued'; data: { position: number } }
  | { event: 'delta'; data: { text: string } }
  | { event: 'retry'; data: { reason: string } }
  | { event: 'done'; data: { result: T; meta: DoneMeta } & Record<string, unknown> }
  | { event: 'error'; data: { message: string } }

export async function* streamPost<T>(path: string, body: unknown, signal?: AbortSignal): AsyncGenerator<StreamEvent<T>> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch', Accept: 'text/event-stream' },
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok || !res.body) {
    const err = await res.json().catch(() => null)
    throw new ApiError(res.status, err?.detail ?? res.statusText)
  }

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value.replace(/\r\n/g, '\n')
    let sep: number
    while ((sep = buffer.indexOf('\n\n')) !== -1) {
      const block = buffer.slice(0, sep)
      buffer = buffer.slice(sep + 2)
      const parsed = parseBlock(block)
      if (parsed) yield parsed as StreamEvent<T>
    }
  }
}

function parseBlock(block: string): { event: string; data: unknown } | null {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split('\n')) {
    if (line.startsWith(':')) continue // keep-alive comment
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
  }
  if (!data.length) return null
  return { event, data: JSON.parse(data.join('\n')) }
}
