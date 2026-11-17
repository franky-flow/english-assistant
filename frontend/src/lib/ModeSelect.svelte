<script lang="ts">
  import type { Mode, User } from './api'

  let { user, mode = $bindable(), disabled = false }: { user: User; mode: Mode; disabled?: boolean } = $props()
</script>

{#if user.cloud_allowed}
  <select bind:value={mode} {disabled} class="rounded-lg border border-slate-300 px-3 py-2 text-sm">
    <option value="quick">Quick (local)</option>
    <option value="deep">Deep (cloud)</option>
  </select>
{/if}
