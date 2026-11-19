import { svelte } from '@sveltejs/vite-plugin-svelte'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig, loadEnv } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  return {
    // Served behind the host nginx at /assistant/ (see deployment/).
    base: '/assistant/',
    plugins: [
      svelte(),
      tailwindcss(),
      VitePWA({
        // Ask before activating a new version, so an update never reloads the page mid-correction.
        registerType: 'prompt',
        includeAssets: ['favicon.ico', 'apple-touch-icon-180x180.png', 'icon.svg'],
        manifest: {
          name: 'English Assistant',
          short_name: 'English',
          description: 'Your English tutor: corrections, lookups, questions and spaced-repetition review.',
          lang: 'en',
          start_url: '/assistant/',
          scope: '/assistant/',
          display: 'standalone',
          background_color: '#f8fafc',
          theme_color: '#4f46e5',
          icons: [
            { src: 'pwa-64x64.png', sizes: '64x64', type: 'image/png' },
            { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
            { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
            { src: 'maskable-icon-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
          ],
        },
        workbox: {
          // The app shell works offline; API responses are never cached by the service worker
          // (offline review keeps its own copy of the due cards in IndexedDB).
          globPatterns: ['**/*.{js,css,html,svg,png,ico,webmanifest}'],
          navigateFallback: '/assistant/index.html',
          navigateFallbackDenylist: [/^\/assistant\/api\//],
          cleanupOutdatedCaches: true,
        },
      }),
    ],
    server: {
      proxy: {
        // Local dev: point at the API running on oci-server, e.g.
        //   VITE_API_TARGET=http://frankyclaw-server.tailef14cf.ts.net:8090 npm run dev
        '/assistant/api': { target: env.VITE_API_TARGET || 'http://localhost:8090', changeOrigin: true },
      },
    },
  }
})
