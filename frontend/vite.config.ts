import { svelte } from '@sveltejs/vite-plugin-svelte'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  return {
    // Served behind the host nginx at /assistant/ (see deployment/).
    base: '/assistant/',
    plugins: [svelte(), tailwindcss()],
    server: {
      proxy: {
        // Local dev: point at the API running on oci-server, e.g.
        //   VITE_API_TARGET=http://frankyclaw-server.tailef14cf.ts.net:8090 npm run dev
        '/assistant/api': { target: env.VITE_API_TARGET || 'http://localhost:8090', changeOrigin: true },
      },
    },
  }
})
