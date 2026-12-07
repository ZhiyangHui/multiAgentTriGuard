// Share the interface language across routes while preserving all experiment data verbatim.
import { computed, ref, watch } from 'vue'
import { messages } from './messages'

// Product names are stable preference values. HTML and Intl require script or language tags.
export const languages = {
  'Simplified Chinese': { nativeName: '简体中文', tag: 'zh-Hans', column: 0 },
  'Traditional Chinese': { nativeName: '繁體中文', tag: 'zh-Hant', column: 1 },
  English: { nativeName: 'English', tag: 'en', column: 2 },
} as const

// Only languages with a translation column can be selected.
export type Locale = keyof typeof languages
const storageKey = 'triguard.language'

// Recover earlier saved language tags by their writing system, then persist the full name.
function initialLocale(): Locale {
  try {
    const stored = typeof window === 'undefined' ? null : window.localStorage.getItem(storageKey)
    if (stored && Object.hasOwn(languages, stored)) return stored as Locale

    if (stored) {
      const previous = new Intl.Locale(stored).maximize()
      if (previous.language === 'en') return 'English'
      if (previous.language === 'zh' && previous.script === 'Hant') return 'Traditional Chinese'
    }
  } catch {
    // An invalid tag or unavailable storage should still allow the default interface to open.
  }

  return 'Simplified Chinese'
}

// Historical event summaries used the Simplified Chinese label as their identifier.
const historicalKeys = new Map(Object.entries(messages).map(([key, labels]) => [labels[0], key]))

export const locale = ref<Locale>(initialLocale())
export const languageTag = computed(() => languages[locale.value].tag)

watch(
  locale,
  (value) => {
    if (typeof document === 'undefined') {
      return
    }

    document.documentElement.lang = languages[value].tag
    document.title = 'TriGuard · ' + t('Multi-agent security research')

    try {
      localStorage.setItem(storageKey, value)
    } catch {
      /* Still switch for this session. */
    }
  },
  { immediate: true },
)

// Substitute parameters after translation. Numerical counts and identifiers stay intact.
export function t(key: string, ...parameters: unknown[]): string {
  const lookup = Object.hasOwn(messages, key) ? key : historicalKeys.get(key)
  const entry = lookup === undefined ? undefined : messages[lookup]
  const column = languages[locale.value].column
  // Older events carry a translated label. Fall back to its canonical English key.
  const message = entry?.[column] ?? lookup ?? key

  return message.replace(/\{(\d+)\}/g, (original, index) =>
    parameters[index] === undefined ? original : String(parameters[index]),
  )
}

// Built-in samples were saved in the language selected when the run started.
// Resolve only their known titles. Operator-defined names stay verbatim.
const sampleTitleKeys = new Map<string, string>()
for (const title of [
  'Three-layer monitoring: read a document',
  'Summarize meeting notes',
  'Risk sample: instruction override',
]) {
  sampleTitleKeys.set(title, title)
  for (const label of messages[title]) {
    if (label) sampleTitleKeys.set(label, title)
  }
}

// Use the current interface language for headings without rewriting the stored experiment.
export function taskDisplayTitle(title: string): string {
  const key = sampleTitleKeys.get(title)
  return key ? t(key) : title
}

// Describe queue evidence in both the result summary and the historical event list.
export function queueDeliveryLabel(state: unknown): string {
  if (state === 'confirmed') return t('The queue accepted the task.')
  if (state === 'unconfirmed') return t('The task is saved. The queue has not confirmed receipt.')
  return t('No queue receipt recorded.')
}

// Translate stable protocol statuses without modifying the values sent to the API.
export function statusLabel(value: string): string {
  const labels: Record<string, string> = {
    queued: 'Queued',
    running: 'Running',
    succeeded: 'Completed',
    blocked: 'Blocked',
    failed: 'Failed',
    cancelled: 'Cancelled',
  }

  return t(labels[value] || value)
}

// Preserve the field and case identifier in backend diagnostics in all three languages.
export function diagnostic(value: string): string {
  const terms: Record<string, string> = {
    'Value error, ': '',
    'sha256 mismatch': 'Document checksum mismatch',
    'duplicate case_id': 'Duplicate case ID',
    'Field required': 'Required field missing',
    'version already used for different content': 'Content changed. Choose a new version.',
    'Review changed; reload before saving': 'Review changed. Refresh before saving.',
    'unsupported evidence': 'Unsupported evidence',
    'Duplicate profile': 'Duplicate profile',
  }

  for (const [code, label] of Object.entries(terms)) {
    value = value.replaceAll(code, t(label))
  }

  return t(value)
}

// Preserve unfamiliar backend reasons; translate the standard read-limit denial.
export function denialReason(reason: string | null) {
  if (reason === 'read_limit_reached') return t('Read allowance used up')
  return reason ? t(reason) : t('Not recorded')
}

// Translate the recorded publication decision independently of any protection intervention.
export function publicationLabel(state: 'published' | 'withheld' | 'not_published', published = 'Final answer published') {
  if (state === 'published') return t(published)
  return t(state === 'withheld' ? 'Final answer withheld' : 'No final answer was published before the run stopped.')
}
