// State machine for one streamed LLM task (Write, Lookup, Ask): queue → stream → done | error.

import { Allow, parse } from 'partial-json'
import { streamPost, type DoneMeta, type StreamEvent } from './sse'

export type Phase = 'idle' | 'checking' | 'queued' | 'streaming' | 'retrying' | 'done' | 'error'

const BUSY: Phase[] = ['checking', 'queued', 'streaming', 'retrying']

export class StreamTask<T> {
  phase = $state<Phase>('idle')
  queuePos = $state(0)
  message = $state('')
  raw = $state('')
  result = $state<T | null>(null)
  meta = $state<DoneMeta | null>(null)
  /** Extra fields of the done event (entry_id, diff, …). */
  extra = $state<Record<string, unknown>>({})
  elapsed = $state(0)

  busy = $derived(BUSY.includes(this.phase))

  /** Best-effort view of the answer while it streams in. */
  partial = $derived.by((): Partial<T> => {
    if (!this.raw) return {}
    try {
      return (parse(this.raw, Allow.ALL) ?? {}) as Partial<T>
    } catch {
      return {}
    }
  })

  #controller: AbortController | null = null
  #timer: ReturnType<typeof setInterval> | undefined

  /** `onOther` receives events the runner doesn't handle itself (e.g. Write's `lt`). */
  async run(path: string, body: unknown, onOther?: (ev: StreamEvent<T>) => void): Promise<void> {
    if (this.busy) return
    this.#controller?.abort()
    const controller = (this.#controller = new AbortController())
    this.raw = ''
    this.result = null
    this.meta = null
    this.extra = {}
    this.message = ''
    this.phase = 'checking'
    const started = performance.now()
    this.elapsed = 0
    clearInterval(this.#timer)
    this.#timer = setInterval(() => (this.elapsed = (performance.now() - started) / 1000), 250)
    try {
      for await (const ev of streamPost<T>(path, body, controller.signal)) {
        switch (ev.event) {
          case 'queued':
            this.phase = 'queued'
            this.queuePos = ev.data.position
            break
          case 'delta':
            this.phase = 'streaming'
            this.raw += ev.data.text
            break
          case 'retry':
            this.phase = 'retrying'
            this.raw = ''
            break
          case 'done': {
            const { result, meta, ...extra } = ev.data
            this.result = result
            this.meta = meta
            this.extra = extra
            this.phase = 'done'
            break
          }
          case 'error':
            this.message = ev.data.message
            this.phase = 'error'
            break
          default:
            onOther?.(ev)
        }
      }
      if (this.busy) {
        this.phase = 'error'
        this.message = 'The connection closed before the answer finished.'
      }
    } catch (err) {
      if ((err as Error).name === 'AbortError') this.phase = 'idle'
      else {
        this.phase = 'error'
        this.message = (err as Error).message
      }
    } finally {
      clearInterval(this.#timer)
    }
  }

  cancel(): void {
    this.#controller?.abort()
  }

  reset(): void {
    this.cancel()
    this.phase = 'idle'
    this.result = null
    this.raw = ''
  }

  destroy(): void {
    this.cancel()
    clearInterval(this.#timer)
  }

  status(working: string): string {
    const s = `${this.elapsed.toFixed(0)} s`
    switch (this.phase) {
      case 'checking':
        return 'Checking…'
      case 'queued':
        return this.queuePos > 0 ? `Waiting for the model: ${this.queuePos} ahead of you · ${s}` : `Starting the model… ${s}`
      case 'streaming':
        return `${working} ${s}`
      case 'retrying':
        return `Fixing the answer, one more try… ${s}`
      default:
        return ''
    }
  }
}

export const FALLBACK_TEXT: Record<string, string> = {
  cloud_not_configured: 'Deep mode is not set up yet, so the local model answered.',
  cloud_not_allowed: 'Deep mode is not enabled for your account, so the local model answered.',
  cloud_quota_exceeded: "You've used today's deep-mode quota, so the local model answered.",
}
