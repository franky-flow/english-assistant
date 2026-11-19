import { defineConfig, devices } from '@playwright/test'

// Smoke test against a running deployment (not part of `make check`): `make smoke` from the repo root
// creates a throwaway user on the server, runs this, and deletes the user.
export default defineConfig({
  testDir: 'e2e',
  timeout: 240_000, // one real Write correction on the local model takes ~30 s, more if queued
  retries: 0,
  reporter: 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'https://frankyclaw-server.tailef14cf.ts.net',
    ignoreHTTPSErrors: true, // the host currently serves a self-signed certificate
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'mobile', use: { ...devices['Pixel 7'] } }],
})
