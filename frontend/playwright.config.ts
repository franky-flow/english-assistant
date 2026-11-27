import { defineConfig, devices } from '@playwright/test'

// Smoke test against a running deployment (not part of `make check`): `make smoke` from the repo root
// creates a throwaway user on the server, runs this, and deletes the user.
export default defineConfig({
  testDir: 'e2e',
  timeout: 420_000, // a real Write correction and a translation on the local model, ~30 s each, more if queued
  retries: 0,
  reporter: 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'https://fran-english.duckdns.org',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'mobile', use: { ...devices['Pixel 7'] } }],
})
