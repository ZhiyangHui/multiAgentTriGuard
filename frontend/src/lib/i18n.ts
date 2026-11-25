// Share the interface language across routes while preserving all experiment data verbatim.
import { ref, watch } from 'vue'
import { messages } from './messages'

// Use script tags for Simplified Chinese and Traditional Chinese, and a language tag for English.
export type Locale = 'zh-Hans' | 'zh-Hant' | 'en'
const storageKey = 'triguard.language'

// Fall back to Simplified Chinese when browser storage is disabled or unavailable.
function initialLocale(): Locale {
  if (typeof window === 'undefined') {
    return 'zh-Hans'
  }

  try {
    const stored = localStorage.getItem(storageKey)
    if (stored && stored !== 'en') {
      const previous = new Intl.Locale(stored).maximize()
      if (previous.language === 'zh' && previous.script === 'Hant') return 'zh-Hant'
    }
    if (stored === 'en') {
      return stored
    }
  } catch {
    /* Privacy settings and server-side tests may omit local storage. */
  }

  return 'zh-Hans'
}

// Historical event summaries used the Simplified Chinese label as their identifier.
const historicalKeys = new Map(Object.entries(messages).map(([key, labels]) => [labels[0], key]))

export const locale = ref<Locale>(initialLocale())
watch(
  locale,
  (value) => {
    if (typeof document === 'undefined') {
      return
    }

    document.documentElement.lang = value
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
  const column = locale.value === 'zh-Hans' ? 0 : locale.value === 'zh-Hant' ? 1 : 2
  const message = entry?.[column] ?? key

  return message.replace(/\{(\d+)\}/g, (original, index) =>
    parameters[index] === undefined ? original : String(parameters[index]),
  )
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
