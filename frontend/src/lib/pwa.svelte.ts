// Installable app: service worker updates and online/offline state.

import { registerSW } from 'virtual:pwa-register'

export const pwa = $state({ needRefresh: false, online: navigator.onLine })

let updateSW: ((reload?: boolean) => Promise<void>) | undefined

export function startPwa(): void {
  // registerType 'prompt': a new version waits until the user chooses to reload.
  updateSW = registerSW({
    onNeedRefresh() {
      pwa.needRefresh = true
    },
  })
  window.addEventListener('online', () => (pwa.online = true))
  window.addEventListener('offline', () => (pwa.online = false))
}

export const applyUpdate = () => updateSW?.(true)
