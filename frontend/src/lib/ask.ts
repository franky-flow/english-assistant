// Ask (backend: app/ask/schema.py).

import DOMPurify from 'dompurify'
import { marked } from 'marked'

export interface AskResult {
  answer_md: string
  examples: string[]
  related_topics: string[]
  suggested_cards: { front: string; back: string }[]
}

/** Model output is untrusted: render Markdown, then sanitize before {@html}. */
export function renderMarkdown(md: string): string {
  return DOMPurify.sanitize(marked.parse(md, { async: false, gfm: true, breaks: true }))
}
