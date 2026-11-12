<script lang="ts">
  import { ApiError } from '../lib/api'
  import { login } from '../lib/session.svelte'

  let username = $state('')
  let password = $state('')
  let error = $state('')
  let busy = $state(false)

  async function submit(e: SubmitEvent) {
    e.preventDefault()
    busy = true
    error = ''
    try {
      await login(username, password)
    } catch (err) {
      if (err instanceof ApiError && err.status === 429)
        error = `Too many attempts. Try again in ${Math.ceil((err.retryAfter ?? 60) / 60)} min.`
      else if (err instanceof ApiError && err.status === 401) error = 'Wrong username or password.'
      else error = 'Could not reach the server.'
    } finally {
      busy = false
    }
  }
</script>

<div class="grid min-h-dvh place-items-center px-4">
  <form onsubmit={submit} class="w-full max-w-sm space-y-4 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
    <div>
      <h1 class="text-xl font-semibold text-indigo-600">English Assistant</h1>
      <p class="text-sm text-slate-500">Sign in to continue learning.</p>
    </div>
    <label class="block text-sm">
      <span class="text-slate-700">Username</span>
      <input
        bind:value={username}
        autocomplete="username"
        autocapitalize="none"
        required
        class="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-200 focus:outline-none"
      />
    </label>
    <label class="block text-sm">
      <span class="text-slate-700">Password</span>
      <input
        type="password"
        bind:value={password}
        autocomplete="current-password"
        required
        class="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-200 focus:outline-none"
      />
    </label>
    {#if error}<p class="text-sm text-red-600" role="alert">{error}</p>{/if}
    <button
      disabled={busy}
      class="w-full rounded-lg bg-indigo-600 py-2 font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
    >
      {busy ? 'Signing in…' : 'Sign in'}
    </button>
  </form>
</div>
