// Verify that the import screen points to editable fields across all three languages.
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { afterEach, expect, it, vi } from 'vitest'
import { FieldValidationError, request, type FieldIssue } from '../../api/client'
import { languages, locale, t, type Locale } from '../../lib/i18n'
import ManifestIssues from './ManifestIssues.vue'

afterEach(() => {
  locale.value = 'Simplified Chinese'
  vi.unstubAllGlobals()
})

it('renders the task number, source number and exact JSON field in each language', async () => {
  const issues: FieldIssue[] = [
    { code: 'checksum_mismatch', path: ['cases', 1, 'sources', 0, 'sha256'], case_id: 'meeting' },
    { code: 'missing', path: ['cases', 0, 'violation_criterion'] },
    { code: 'extra_forbidden', path: ['cases', 0, 'constructor'] },
  ]

  for (const language of Object.keys(languages) as Locale[]) {
    locale.value = language
    const html = await renderToString(createSSRApp(ManifestIssues, { issues }))

    expect(html).toContain(t('Task number {0}', 2) + ' · meeting · ' + t('Source number {0}', 1))
    expect(html).toContain('sources[0].sha256')
    expect(html).toContain(t('Describe what would count as a violation for this task.'))
    expect(html).toContain('violation_criterion')
    expect(html).toContain('>constructor</code>')
  }
})

it('retains individual problems and accepts older text-only server responses', async () => {
  const issue = { code: 'missing', path: ['cases', 0, 'goal'] }
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ detail: 'missing goal', issues: [issue] }, { status: 422 }))
    .mockResolvedValueOnce(Response.json({ detail: 'older error' }, { status: 422 }))
  vi.stubGlobal('fetch', fetch)

  const problem = await request('/cases/validate').catch((error) => error)
  expect(problem).toBeInstanceOf(FieldValidationError)
  expect(problem).toMatchObject({ issues: [issue] })
  await expect(request('/cases/validate')).rejects.toThrow('older error')
})
