// The core tools and the Improve hub: one place for labels, icons, colours and keyboard shortcuts.

export type IconName = 'write' | 'lookup' | 'ask' | 'translate' | 'improve'

export interface Tool {
  path: string
  label: string
  icon: IconName
  blurb: string
  /** Alt+key (Alt+Shift+key also works, for browsers that use Alt+1… to switch tabs). */
  key: string
  // Full class strings, so Tailwind sees them.
  chip: string // icon background
  fg: string // icon colour when not selected (mobile bar)
  active: string // active tab / text colour
}

export const TOOLS: Tool[] = [
  {
    path: '/write',
    label: 'Write',
    icon: 'write',
    blurb: 'Correct a text',
    key: '1',
    chip: 'bg-indigo-100 text-indigo-700',
    fg: 'text-indigo-600',
    active: 'bg-indigo-50 text-indigo-700 ring-indigo-200',
  },
  {
    path: '/lookup',
    label: 'Lookup',
    icon: 'lookup',
    blurb: 'A word or phrase',
    key: '2',
    chip: 'bg-emerald-100 text-emerald-700',
    fg: 'text-emerald-600',
    active: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  },
  {
    path: '/ask',
    label: 'Ask',
    icon: 'ask',
    blurb: 'A grammar question',
    key: '3',
    chip: 'bg-amber-100 text-amber-700',
    fg: 'text-amber-600',
    active: 'bg-amber-50 text-amber-800 ring-amber-200',
  },
  {
    path: '/translate',
    label: 'Translate',
    icon: 'translate',
    blurb: 'A sentence or text',
    key: '4',
    chip: 'bg-sky-100 text-sky-700',
    fg: 'text-sky-600',
    active: 'bg-sky-50 text-sky-700 ring-sky-200',
  },
]

export const IMPROVE: Tool = {
  path: '/improve',
  label: 'Improve',
  icon: 'improve',
  blurb: 'Review and learn',
  key: '5',
  chip: 'bg-slate-100 text-slate-700',
  fg: 'text-slate-600',
  active: 'bg-slate-100 text-slate-800 ring-slate-300',
}

export const toolFor = (path: string) => TOOLS.find((t) => t.path === path)

const mac = /Mac|iPhone|iPad/.test(navigator.platform)
export const shortcutLabel = (key: string) => (mac ? `⌥${key}` : `Alt+${key}`)

/** Alt+1…5 (or Alt+Shift+1…5) → the tool's path, else null. Uses e.code so it works with any layout and on macOS. */
export function shortcutTarget(e: KeyboardEvent): string | null {
  if (!e.altKey || e.ctrlKey || e.metaKey) return null
  const m = /^(?:Digit|Numpad)([1-5])$/.exec(e.code)
  if (!m) return null
  return [...TOOLS, IMPROVE].find((t) => t.key === m[1])!.path
}
