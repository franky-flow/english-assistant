<script lang="ts">
  import { ApiError, type CEFR, type ExplainLang, type Mode, type User } from '../lib/api'
  import { href, navigate } from '../lib/router.svelte'
  import { changePassword, logout, saveSettings } from '../lib/session.svelte'

  let { user }: { user: User } = $props()

  // Form mirrors the saved user and resyncs whenever it changes (e.g. after saving).
  let form = $state({
    display_name: '',
    cefr_level: 'B1' as CEFR,
    explain_lang: 'es' as ExplainLang,
    default_mode: 'quick' as Mode,
    auto_cloze: false,
  })
  $effect.pre(() => {
    form = {
      display_name: user.display_name,
      cefr_level: user.cefr_level,
      explain_lang: user.explain_lang,
      default_mode: user.default_mode,
      auto_cloze: user.auto_cloze,
    }
  })
  let status = $state('')
  let pw = $state({ current: '', next: '' })
  let pwStatus = $state('')

  const levels: { value: CEFR; label: string }[] = [
    { value: 'A2', label: 'A2 · Elementary' },
    { value: 'B1', label: 'B1 · Intermediate' },
    { value: 'B2', label: 'B2 · Upper intermediate' },
    { value: 'C1', label: 'C1 · Advanced' },
  ]

  async function save(e: SubmitEvent) {
    e.preventDefault()
    status = 'Saving…'
    try {
      await saveSettings(form)
      status = 'Saved'
    } catch (err) {
      status = err instanceof ApiError ? err.message : 'Could not save'
    }
  }

  async function savePassword(e: SubmitEvent) {
    e.preventDefault()
    pwStatus = ''
    try {
      await changePassword(pw.current, pw.next)
      pw = { current: '', next: '' }
      pwStatus = 'Password changed. Other devices were signed out.'
    } catch (err) {
      pwStatus = err instanceof ApiError ? err.message : 'Could not change password'
    }
  }

  async function signOut() {
    await logout()
    navigate('/', true)
  }

  const field =
    'mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-200 focus:outline-none'
</script>

<h1 class="text-2xl font-semibold">Settings</h1>

<form onsubmit={save} class="mt-6 space-y-4 rounded-xl bg-white p-5 shadow-sm ring-1 ring-slate-200">
  <label class="block text-sm">
    <span class="text-slate-700">Display name</span>
    <input bind:value={form.display_name} required maxlength="100" class={field} />
  </label>
  <label class="block text-sm">
    <span class="text-slate-700">Your English level</span>
    <select bind:value={form.cefr_level} class={field}>
      {#each levels as l (l.value)}<option value={l.value}>{l.label}</option>{/each}
    </select>
  </label>
  <label class="block text-sm">
    <span class="text-slate-700">Explanations in</span>
    <select bind:value={form.explain_lang} class={field}>
      <option value="es">Spanish</option>
      <option value="en">English</option>
    </select>
  </label>
  <label class="block text-sm">
    <span class="text-slate-700">Default answer mode</span>
    <select bind:value={form.default_mode} class={field}>
      <option value="quick">Quick · local model (free, ~30 s)</option>
      <option value="deep" disabled={!user.cloud_allowed}>
        Deep · cloud model{user.cloud_allowed ? ` (${user.cloud_daily_limit}/day)` : ' (ask the admin)'}
      </option>
    </select>
  </label>
  <label class="flex items-center gap-2 text-sm">
    <input type="checkbox" bind:checked={form.auto_cloze} class="size-4 rounded" />
    <span class="text-slate-700">Turn every corrected mistake into a review card automatically</span>
  </label>
  <div class="flex items-center gap-3">
    <button class="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-700">Save</button>
    <span class="text-sm text-slate-500" aria-live="polite">{status}</span>
  </div>
</form>

<form onsubmit={savePassword} class="mt-6 space-y-4 rounded-xl bg-white p-5 shadow-sm ring-1 ring-slate-200">
  <h2 class="font-medium">Change password</h2>
  <label class="block text-sm">
    <span class="text-slate-700">Current password</span>
    <input type="password" bind:value={pw.current} autocomplete="current-password" required class={field} />
  </label>
  <label class="block text-sm">
    <span class="text-slate-700">New password (min. 10 characters)</span>
    <input type="password" bind:value={pw.next} autocomplete="new-password" minlength="10" required class={field} />
  </label>
  <div class="flex items-center gap-3">
    <button class="rounded-lg bg-slate-800 px-4 py-2 font-medium text-white hover:bg-slate-900">Change</button>
    <span class="text-sm text-slate-500" aria-live="polite">{pwStatus}</span>
  </div>
</form>

<div class="mt-6 flex items-center gap-4">
  <button onclick={signOut} class="text-sm text-red-600 hover:underline">Sign out</button>
  {#if user.is_admin}<a href={href('/admin')} class="text-sm text-slate-500 hover:underline">Admin: users and model usage</a>{/if}
</div>
