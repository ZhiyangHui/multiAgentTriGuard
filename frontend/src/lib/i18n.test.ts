// Verify language changes on mounted views without changing saved experimental evidence.
import { computed } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import { diagnostic, languages, locale, statusLabel, t, type Locale } from './i18n'
import { messages } from './messages'

afterEach(() => {
  locale.value = 'Simplified Chinese'
})
describe('language switching', () => {
  it('updates labels and counts immediately across all three locales', () => {
    const title = computed(() => t('Multiple tasks'))
    const count = computed(() => t('{0} checks · {1} denials', 3, 1))
    expect(title.value).toBe(messages['Multiple tasks']![0])
    locale.value = 'Traditional Chinese'
    expect(title.value).toBe(messages['Multiple tasks']![1])
    expect(statusLabel('blocked')).toBe(messages.Blocked![1])
    locale.value = 'English'
    expect(title.value).toBe('Multiple tasks')
    // Old database events carry the original label; newly written events use the English key.
    expect(t(messages['Message inspection passed']![0])).toBe('Message allowed')
    expect(count.value).toBe('3 checks · 1 denials')
    expect(diagnostic('room-risk: sha256 mismatch')).toBe('room-risk: Document checksum mismatch')
  })

  it('reads historical labels in English even when the catalog uses the key as its label', () => {
    locale.value = 'English'

    const key = 'Version {0} · Passage {1}'
    expect(t(messages[key]![0], 1, 2)).toBe('Version 1 · Passage 2')
    expect(t('A user-supplied label')).toBe('A user-supplied label')
  })

  it('translates each assessment stage without implying a passing verdict', () => {
    const stages = ['assessment.queued', 'assessment.started', 'task.completion_assessed', 'assessment.failed']
    const labels = computed(() => stages.map(stage => t(stage)))

    for (const language of Object.keys(languages) as Locale[]) {
      locale.value = language
      expect(new Set(labels.value).size).toBe(stages.length)
      expect(labels.value.every(label => !stages.includes(label))).toBe(true)
      expect(labels.value).toEqual(stages.map(stage => messages[stage][languages[language].column]))
    }

    locale.value = 'English'
    expect(labels.value[2]).toBe('Task assessment result saved')
  })

  it('preserves every interpolation slot in all three display languages', () => {
    for (const language of Object.keys(languages) as Locale[]) {
      locale.value = language

      for (const source of Object.keys(messages)) {
        const slots = source.match(/\{\d+\}/g)?.sort() ?? []
        expect(t(source).match(/\{\d+\}/g)?.sort() ?? []).toEqual(slots)
      }
    }
  })
})
