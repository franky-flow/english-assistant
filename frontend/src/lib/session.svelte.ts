import { api, ApiError, type SettingsPatch, type User } from './api'

export const session = $state<{ user: User | null; loading: boolean }>({ user: null, loading: true })

export async function loadSession(): Promise<void> {
  session.loading = true
  try {
    session.user = await api<User>('/auth/me')
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 401)) console.error(e)
    session.user = null
  } finally {
    session.loading = false
  }
}

export async function login(username: string, password: string): Promise<void> {
  session.user = await api<User>('/auth/login', { method: 'POST', json: { username, password } })
}

export async function logout(): Promise<void> {
  await api('/auth/logout', { method: 'POST' })
  session.user = null
}

export async function saveSettings(patch: SettingsPatch): Promise<void> {
  session.user = await api<User>('/me/settings', { method: 'PATCH', json: patch })
}

export async function changePassword(current_password: string, new_password: string): Promise<void> {
  await api('/me/password', { method: 'POST', json: { current_password, new_password } })
}
