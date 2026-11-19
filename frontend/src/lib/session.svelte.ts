import { api, ApiError, type SettingsPatch, type User } from './api'
import { clearDevice } from './reviews'

export const session = $state<{ user: User | null; loading: boolean }>({ user: null, loading: true })

// The last user seen, so the installed app still opens (and Review works) without a connection.
// No secrets: the session cookie stays HttpOnly.
const CACHE = 'ea.user'

function remember(user: User | null) {
  session.user = user
  if (user) localStorage.setItem(CACHE, JSON.stringify(user))
  else localStorage.removeItem(CACHE)
}

export async function loadSession(): Promise<void> {
  session.loading = true
  try {
    remember(await api<User>('/auth/me'))
  } catch (e) {
    if (e instanceof ApiError) {
      if (e.status !== 401) console.error(e)
      remember(null)
    } else {
      // No connection: carry on as the cached user; API calls will say they need a connection.
      const cached = localStorage.getItem(CACHE)
      session.user = cached ? (JSON.parse(cached) as User) : null
    }
  } finally {
    session.loading = false
  }
}

export async function login(username: string, password: string): Promise<void> {
  remember(await api<User>('/auth/login', { method: 'POST', json: { username, password } }))
}

export async function logout(): Promise<void> {
  const id = session.user?.id
  await api('/auth/logout', { method: 'POST' })
  if (id !== undefined) await clearDevice(id)
  remember(null)
}

export async function saveSettings(patch: SettingsPatch): Promise<void> {
  remember(await api<User>('/me/settings', { method: 'PATCH', json: patch }))
}

export async function changePassword(current_password: string, new_password: string): Promise<void> {
  await api('/me/password', { method: 'POST', json: { current_password, new_password } })
}
