// Verify language changes on mounted views without changing saved experimental evidence.
import { computed } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import { diagnostic, locale, statusLabel, t } from './i18n'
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

  it('preserves every interpolation slot in the two translations', () => {
    for (const [source, alternatives] of Object.entries(messages)) {
      const slots = source.match(/\{\d+\}/g)?.sort() ?? []
      for (const message of alternatives) {
        expect(message.match(/\{\d+\}/g)?.sort() ?? []).toEqual(slots)
      }
    }
  })
})
