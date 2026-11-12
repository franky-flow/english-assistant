// Minimal history-API router under the Vite base path (/assistant/).

const BASE = import.meta.env.BASE_URL.replace(/\/$/, '')

function current(): string {
  const path = location.pathname.startsWith(BASE) ? location.pathname.slice(BASE.length) : location.pathname
  return path.replace(/\/$/, '') || '/'
}

export const route = $state({ path: current() })

export function navigate(path: string, replace = false): void {
  const url = `${BASE}${path === '/' ? '/' : path}`
  if (replace) history.replaceState(null, '', url)
  else history.pushState(null, '', url)
  route.path = current()
  window.scrollTo(0, 0)
}

export function href(path: string): string {
  return `${BASE}${path}`
}

window.addEventListener('popstate', () => (route.path = current()))

// Intercept same-origin <a href="/assistant/..."> clicks so links don't reload the page.
document.addEventListener('click', (e) => {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
  const a = (e.target as Element | null)?.closest('a')
  if (!a || a.target || a.hasAttribute('download') || a.origin !== location.origin) return
  if (!a.pathname.startsWith(`${BASE}/`) && a.pathname !== BASE) return
  e.preventDefault()
  navigate(a.pathname.slice(BASE.length) || '/')
})
