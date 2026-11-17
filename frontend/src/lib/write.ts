// Types and labels for Write and the mistake log (backend: app/write/).

export type ErrorCategory =
  | 'article'
  | 'preposition'
  | 'verb_tense'
  | 'verb_form'
  | 'subject_verb_agreement'
  | 'word_order'
  | 'false_friend'
  | 'collocation'
  | 'word_choice'
  | 'plural_countable'
  | 'pronoun'
  | 'spelling'
  | 'punctuation'
  | 'capitalization'
  | 'register'
  | 'other'

export const CATEGORY_LABELS: Record<ErrorCategory, string> = {
  article: 'Articles',
  preposition: 'Prepositions',
  verb_tense: 'Verb tense',
  verb_form: 'Verb form',
  subject_verb_agreement: 'Subject–verb agreement',
  word_order: 'Word order',
  false_friend: 'False friend',
  collocation: 'Collocation',
  word_choice: 'Word choice',
  plural_countable: 'Plural / countable',
  pronoun: 'Pronouns',
  spelling: 'Spelling',
  punctuation: 'Punctuation',
  capitalization: 'Capitalization',
  register: 'Register',
  other: 'Other',
}

export function categoryLabel(c: string): string {
  return CATEGORY_LABELS[c as ErrorCategory] ?? c
}

export interface LTMatch {
  offset: number
  length: number
  message: string
  replacements: string[]
  rule_id: string
  category: string
}

export interface WriteError {
  original: string
  correction: string
  category: ErrorCategory
  explanation: string
}

export interface WriteResult {
  corrected: string
  errors: WriteError[]
  overall_feedback: string
}

export interface DiffOp {
  op: 'equal' | 'delete' | 'insert' | 'replace'
  a: string
  b: string
}

export interface Mistake extends WriteError {
  id: number
  entry_id: number
  created_at: string
  card_id: number | null
}

export interface FalseFriendNote {
  word: string
  means: string
  trap: string
  instead: string
}
