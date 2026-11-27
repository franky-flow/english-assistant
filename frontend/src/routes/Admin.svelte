<script lang="ts">
  import { api, type User } from '../lib/api'
  import Columns from '../lib/Columns.svelte'
  import { href } from '../lib/router.svelte'

  let { user: me }: { user: User } = $props()

  interface AdminUser {
    id: number
    username: string
    display_name: string
    is_admin: boolean
    is_active: boolean
    cefr_level: string
    explain_lang: string
    cloud_allowed: boolean
    cloud_daily_limit: number
    created_at: string
    last_seen: string | null
    entries: number
    cards: number
    reviews_7d: number
  }
  interface UsageRow {
    key: string
    calls: number
    cache_hits: number
    failed: number
    tokens_out: number
    avg_latency_s: number | null
    cost_usd: number
  }
  interface Usage {
    days: number
    totals: UsageRow
    by_day: UsageRow[]
    by_user: UsageRow[]
    by_task: UsageRow[]
    by_profile: UsageRow[]
    recent_errors: { created_at: string; task: string; profile: string; username: string | null; error: string | null }[]
  }

  let tab = $state<'users' | 'usage'>('users')
  let users = $state<AdminUser[]>([])
  let usage = $state<Usage | null>(null)
  let days = $state(30)
  let error = $state('')
  let notice = $state('')

  const LEVELS = ['A2', 'B1', 'B2', 'C1']
  const blank = () => ({
    username: '',
    display_name: '',
    password: '',
    cefr_level: 'B1',
    explain_lang: 'es',
    cloud_allowed: false,
    cloud_daily_limit: 20,
    is_admin: false,
  })
  let form = $state(blank())
  let showForm = $state(false)

  const fail = (e: unknown) => (error = (e as Error).message)

  async function loadUsers() {
    users = await api<AdminUser[]>('/admin/users').catch((e) => (fail(e), users))
  }
  async function loadUsage() {
    usage = await api<Usage>(`/admin/usage?days=${days}`).catch((e) => (fail(e), usage))
  }
  $effect(() => {
    if (tab === 'users') loadUsers()
  })
  $effect(() => {
    void days
    if (tab === 'usage') loadUsage()
  })

  async function patch(u: AdminUser, changes: Partial<AdminUser>) {
    error = ''
    try {
      const updated = await api<AdminUser>(`/admin/users/${u.id}`, { method: 'PATCH', json: changes })
      users = users.map((x) => (x.id === u.id ? updated : x))
    } catch (e) {
      fail(e)
      await loadUsers() // undo the optimistic control state
    }
  }

  // A random password is shown once so the admin can pass it on; the user changes it in Settings.
  function randomPassword(): string {
    const bytes = crypto.getRandomValues(new Uint8Array(9))
    return Array.from(bytes, (b) => 'abcdefghjkmnpqrstuvwxyz23456789'[b % 31]).join('').replace(/(.{3})(?!$)/g, '$1-')
  }

  function rename(u: AdminUser) {
    const name = prompt(`Name shown for ${u.username}:`, u.display_name)?.trim()
    if (name && name !== u.display_name) patch(u, { display_name: name })
  }

  async function resetPassword(u: AdminUser) {
    const pw = randomPassword()
    if (!confirm(`Set a new password for ${u.username}? They will be logged out everywhere.`)) return
    try {
      await api(`/admin/users/${u.id}/password`, { method: 'POST', json: { password: pw } })
      notice = `New password for ${u.username}: ${pw} (shown once; they can change it in Settings)`
    } catch (e) {
      fail(e)
    }
  }

  async function create(e: SubmitEvent) {
    e.preventDefault()
    error = ''
    try {
      await api('/admin/users', { method: 'POST', json: form })
      notice = `Created ${form.username.toLowerCase()} with password ${form.password}`
      form = blank()
      showForm = false
      await loadUsers()
    } catch (err) {
      fail(err)
    }
  }

  const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })
  const when = (iso: string | null) => (iso ? dateFmt.format(new Date(iso)) : 'never')
  const dayBars = $derived(
    [...(usage?.by_day ?? [])].reverse().map((d) => ({ key: d.key, value: d.calls, tip: `${d.key}: ${d.calls} calls` })),
  )
</script>

<h1 class="text-2xl font-semibold">Admin</h1>
<div class="mt-3 flex gap-1 border-b border-slate-200">
  {#each [['users', 'Users'], ['usage', 'Model usage']] as [k, label] (k)}
    <button
      onclick={() => (tab = k as 'users' | 'usage')}
      class="-mb-px border-b-2 px-3 py-2 text-sm {tab === k
        ? 'border-indigo-600 font-medium text-indigo-700'
        : 'border-transparent text-slate-600'}">{label}</button
    >
  {/each}
  <a href={href('/admin/llm')} class="ml-auto px-3 py-2 text-sm text-slate-500 hover:underline">Model test</a>
</div>

{#if error}<p class="mt-3 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>{/if}
{#if notice}
  <p class="mt-3 flex gap-3 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">
    <span class="flex-1 font-mono">{notice}</span>
    <button onclick={() => (notice = '')} class="text-emerald-700" aria-label="Dismiss">×</button>
  </p>
{/if}

{#if tab === 'users'}
  <div class="mt-4 space-y-3">
    {#each users as u (u.id)}
      <div class="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200 {u.is_active ? '' : 'opacity-60'}">
        <div class="flex flex-wrap items-baseline gap-x-3">
          <span class="font-medium">{u.display_name}</span>
          <span class="text-sm text-slate-500">{u.username}</span>
          {#if u.is_admin}<span class="text-xs text-indigo-700">admin</span>{/if}
          {#if !u.is_active}<span class="text-xs text-rose-700">disabled</span>{/if}
          <span class="ml-auto text-xs text-slate-400"
            >last seen {when(u.last_seen)} · {u.entries} entries · {u.cards} cards · {u.reviews_7d} reviews this week</span
          >
        </div>
        <div class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
          <label class="flex items-center gap-1"
            >Level
            <select value={u.cefr_level} onchange={(e) => patch(u, { cefr_level: e.currentTarget.value })} class="rounded border-slate-300 py-0.5">
              {#each LEVELS as l (l)}<option>{l}</option>{/each}
            </select>
          </label>
          <label class="flex items-center gap-1"
            >Explanations
            <select value={u.explain_lang} onchange={(e) => patch(u, { explain_lang: e.currentTarget.value })} class="rounded border-slate-300 py-0.5">
              <option value="es">Spanish</option><option value="en">English</option>
            </select>
          </label>
          <label class="flex items-center gap-1">
            <input type="checkbox" checked={u.cloud_allowed} onchange={(e) => patch(u, { cloud_allowed: e.currentTarget.checked })} />
            Cloud model
          </label>
          {#if u.cloud_allowed}
            <label class="flex items-center gap-1"
              ><input
                type="number"
                min="0"
                max="1000"
                value={u.cloud_daily_limit}
                onchange={(e) => patch(u, { cloud_daily_limit: Number(e.currentTarget.value) })}
                class="w-16 rounded border-slate-300 py-0.5"
              /> per day</label
            >
          {/if}
          {#if u.id !== me.id}
            <label class="flex items-center gap-1">
              <input type="checkbox" checked={u.is_admin} onchange={(e) => patch(u, { is_admin: e.currentTarget.checked })} />
              Admin
            </label>
            <button onclick={() => patch(u, { is_active: !u.is_active })} class="text-slate-600 hover:underline"
              >{u.is_active ? 'Disable' : 'Enable'}</button
            >
          {/if}
          <button onclick={() => rename(u)} class="text-slate-600 hover:underline">Rename</button>
          <button onclick={() => resetPassword(u)} class="text-slate-600 hover:underline">Reset password</button>
        </div>
      </div>
    {/each}
  </div>

  {#if showForm}
    <form onsubmit={create} class="mt-4 grid gap-3 rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200 sm:grid-cols-2">
      <label class="text-sm"
        >Username<input bind:value={form.username} required pattern="[a-zA-Z0-9._\-]+" class="mt-1 w-full rounded-lg border-slate-300" /></label
      >
      <label class="text-sm"
        >Name shown<input bind:value={form.display_name} required class="mt-1 w-full rounded-lg border-slate-300" /></label
      >
      <label class="text-sm"
        >Password (10+ characters)
        <span class="mt-1 flex gap-2">
          <input bind:value={form.password} required minlength="10" class="w-full rounded-lg border-slate-300 font-mono" />
          <button type="button" onclick={() => (form.password = randomPassword())} class="text-xs text-indigo-600">Generate</button>
        </span>
      </label>
      <div class="flex flex-wrap items-end gap-3 text-sm">
        <label
          >Level<select bind:value={form.cefr_level} class="mt-1 block rounded-lg border-slate-300"
            >{#each LEVELS as l (l)}<option>{l}</option>{/each}</select
          ></label
        >
        <label
          >Explanations<select bind:value={form.explain_lang} class="mt-1 block rounded-lg border-slate-300"
            ><option value="es">Spanish</option><option value="en">English</option></select
          ></label
        >
        <label class="flex items-center gap-1"><input type="checkbox" bind:checked={form.cloud_allowed} /> Cloud</label>
      </div>
      <div class="flex gap-3 sm:col-span-2">
        <button class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white">Create user</button>
        <button type="button" onclick={() => (showForm = false)} class="text-sm text-slate-600">Cancel</button>
      </div>
    </form>
  {:else}
    <button
      onclick={() => {
        form = { ...blank(), password: randomPassword() }
        showForm = true
      }}
      class="mt-4 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white">New user</button
    >
  {/if}
{:else if usage}
  <div class="mt-4 flex items-center gap-2 text-sm">
    Last
    <select bind:value={days} class="rounded border-slate-300 py-0.5">
      {#each [1, 7, 30, 90] as d (d)}<option value={d}>{d} {d === 1 ? 'day' : 'days'}</option>{/each}
    </select>
  </div>
  <div class="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-5">
    {#each [[usage.totals.calls, 'model calls'], [usage.totals.cache_hits, 'answered from cache'], [usage.totals.failed, 'failed'], [usage.totals.avg_latency_s ?? '–', 'avg seconds per call'], [`$${usage.totals.cost_usd.toFixed(2)}`, 'cloud cost']] as [n, label] (label)}
      <div class="rounded-xl bg-white p-3 ring-1 ring-slate-200">
        <p class="text-xl font-semibold">{n}</p>
        <p class="text-xs text-slate-500">{label}</p>
      </div>
    {/each}
  </div>

  {#if dayBars.length > 1}
    <section class="mt-6">
      <h2 class="text-sm font-medium text-slate-500">Model calls per day (UTC)</h2>
      <Columns data={dayBars} label="Model calls per day" height={80} />
    </section>
  {/if}

  {#each [['By user', usage.by_user], ['By task', usage.by_task], ['By model', usage.by_profile]] as [title, rows] (title)}
    <section class="mt-6">
      <h2 class="text-sm font-medium text-slate-500">{title}</h2>
      <table class="mt-1 w-full text-sm">
        <thead class="text-left text-xs text-slate-500">
          <tr><th class="py-1 font-normal"></th><th class="text-right font-normal">Calls</th><th class="text-right font-normal">Cache</th><th class="text-right font-normal">Failed</th><th class="text-right font-normal">Tokens out</th><th class="text-right font-normal">Avg s</th><th class="text-right font-normal">Cost</th></tr>
        </thead>
        <tbody>
          {#each rows as UsageRow[] as r (r.key)}
            <tr class="border-t border-slate-100 tabular-nums">
              <td class="py-1">{r.key === 'local' ? 'local (quick)' : r.key === 'cloud' ? 'cloud (deep)' : r.key}</td>
              <td class="text-right">{r.calls}</td><td class="text-right">{r.cache_hits}</td>
              <td class="text-right {r.failed ? 'text-rose-700' : ''}">{r.failed}</td>
              <td class="text-right">{r.tokens_out}</td><td class="text-right">{r.avg_latency_s ?? '–'}</td>
              <td class="text-right">${r.cost_usd.toFixed(2)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </section>
  {/each}

  {#if usage.recent_errors.length}
    <section class="mt-6">
      <h2 class="text-sm font-medium text-slate-500">Recent failures</h2>
      <ul class="mt-1 space-y-1 text-sm">
        {#each usage.recent_errors as e, i (i)}
          <li class="text-slate-600">
            {new Date(e.created_at).toLocaleString()} · {e.task} · {e.profile} · {e.username ?? 'system'}
            <span class="block truncate font-mono text-xs text-rose-700">{e.error}</span>
          </li>
        {/each}
      </ul>
    </section>
  {/if}
{/if}
