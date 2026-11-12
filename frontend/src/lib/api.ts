// Thin fetch wrapper for the v2 API. Paths are relative to /assistant/api.

export const API_BASE = `${import.meta.env.BASE_URL.replace(/\/$/, '')}/api`

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public retryAfter?: number,
  ) {
    super(message)
  }
}

function detail(body: unknown, fallback: string): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const d = (body as { detail: unknown }).detail
    if (typeof d === 'string') return d
    if (Array.isArray(d) && d[0]?.msg) return String(d[0].msg)
  }
  return fallback
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: 'same-origin',
    ...rest,
    headers: {
      // Required by the API's CSRF check on every non-GET request.
      'X-Requested-With': 'fetch',
      ...(json !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...headers,
    },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  })
  if (res.status === 204) return undefined as T
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    const retry = Number(res.headers.get('retry-after')) || undefined
    throw new ApiError(res.status, detail(body, res.statusText), retry)
  }
  return body as T
}

// --- types shared with the backend (app/auth/routes.py) ---

export type CEFR = 'A2' | 'B1' | 'B2' | 'C1'
export type ExplainLang = 'es' | 'en'
export type Mode = 'quick' | 'deep'

export interface User {
  id: number
  username: string
  display_name: string
  is_admin: boolean
  cefr_level: CEFR
  explain_lang: ExplainLang
  default_mode: Mode
  auto_cloze: boolean
  cloud_allowed: boolean
  cloud_daily_limit: number
}

export type SettingsPatch = Partial<Pick<User, 'display_name' | 'cefr_level' | 'explain_lang' | 'default_mode' | 'auto_cloze'>>
