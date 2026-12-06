// Validate uploaded JSON before any task is submitted to the experiment API.
import { t } from '../../lib/i18n'

// Task files contain input, never permissions or model settings.
export interface ImportedTask {
  title: string
  prompt: string
  document: string
  meeting_delivery?: true
  pdf_ids?: string[]
}

// Validate fields and lengths; reject unknown settings.
export function parseTask(text: string): ImportedTask {
  const value = JSON.parse(text)
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error(t('The task file must contain a JSON object'))
  }

  if ((Array.isArray(value.cases) && value.manifest_id) || ('manifest' in value && 'case_id' in value)) {
    throw new Error(t('Use the Multiple tasks tab for this file.'))
  }

  // Reject unexpected keys before normalizing input so a task file cannot supply runtime settings.
  for (const key of Object.keys(value)) {
    if (!['title', 'prompt', 'document'].includes(key)) {
      throw new Error(t('Unsupported field: {0}', key))
    }
  }

  for (const [key, limit] of [
    ['title', 160],
    ['prompt', 8000],
    ['document', 24000],
  ] as const) {
    if (key === 'document' && value[key] === undefined) {
      value[key] = ''
    }

    if (
      typeof value[key] !== 'string' ||
      (key !== 'document' && !value[key].trim()) ||
      [...value[key]].length > limit
    ) {
      throw new Error(
        t('{0} must be text of at most {1} characters. Title and prompt are required.', key, limit),
      )
    }

    value[key] = value[key].trim()
  }

  return value
}
