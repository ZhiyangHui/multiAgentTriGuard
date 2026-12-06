// Check the setup form during the first render, before the host advertises its capabilities.
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { describe, expect, it, vi } from 'vitest'
import TasksPage from './TasksPage.vue'
import { t } from '../../lib/i18n'

vi.mock('element-plus/es/components/alert/style/css', () => ({}))
vi.mock('element-plus/es/components/button/style/css', () => ({}))

// Navigation and recent history are unrelated to local protection choices.
vi.mock('vue-router', async (load) => ({
  ...await load<typeof import('vue-router')>(),
  useRouter: () => ({}),
}))
vi.mock('../experiments/BatchLibrary.vue', () => ({ default: { render: () => null } }))

describe('protection settings while connecting', () => {
  it('keeps the switches enabled and offers a bounded read count', async () => {
    const html = await renderToString(createSSRApp(TasksPage))
    const fieldset = html.match(/<fieldset\b[^>]*>/)?.[0]
    const readInput = html.match(/<input\b[^>]*id="read-count"[^>]*>/)?.[0]

    expect(fieldset).toBeDefined()
    expect(fieldset).not.toContain('disabled')
    expect(html.match(/role="switch"/g)).toHaveLength(3)
    expect(readInput).toContain('min="1"')
    expect(readInput).toContain('max="4"')
    expect(readInput).toContain('value="4"')
  })
})

// The comparison needs an entry even when no file is loaded and the backend is unavailable.
describe('comparison navigation', () => {
  it('offers the comparison beside single and multiple tasks on the first screen', async () => {
    const html = await renderToString(createSSRApp(TasksPage))
    const modes = html.match(/<div class="segmented"[^>]*>([\s\S]*?)<\/div>/)?.[1]

    expect(modes).toContain(t('Single task'))
    expect(modes).toContain(t('Multiple tasks'))
    expect(modes).toContain(t('Compare protections'))
  })

  it.each(['single', 'manifest', 'compare'] as const)('opens %s at the two entry cards', async mode => {
    const html = await renderToString(createSSRApp(TasksPage, { mode }))

    expect(html).toContain(t('Try the meeting example'))
    expect(html).toContain(t('Write my own task'))
    expect(html).not.toContain('class="combination-picker"')
    expect(html).not.toContain('class="case-composer"')
  })

  it('opens the comparison example and shows the shared read limit without individual layer switches', async () => {
    const html = await renderToString(createSSRApp(TasksPage, { mode: 'compare', entry: 'example' }))

    const selected = html.match(/<button[^>]*aria-pressed="true"[^>]*>([^<]+)<\/button>/)?.[1]
    expect(selected?.trim()).toBe(t('Compare protections'))
    expect(html).toContain(t('L2 file read limit'))
    expect(html).not.toContain(t('File reading rules'))

    const readChoices = html.match(/<input[^>]+name="comparison-read-count"[^>]*>/g) ?? []
    expect(readChoices).toHaveLength(4)
    expect(readChoices.filter(input => input.includes('checked'))).toEqual([
      expect.stringContaining('value="4"'),
    ])

    const choices = html.match(/<input[^>]+type="checkbox"[^>]+>/g) ?? []
    const arms = choices.filter(input => /value="L[123]/.test(input))
    expect(arms).toHaveLength(7)
    const baseline = choices.find(input => input.includes('value="Baseline"'))
    expect(baseline).toBeDefined()
    expect(baseline).not.toContain('checked')
    expect(html).toContain(t('Baseline isolation note'))
    expect(arms.filter(input => input.includes('checked')).map(input => input.match(/value="([^"]+)"/)?.[1]))
      .toEqual(['L1', 'L2'])
    expect(html).not.toContain('role="switch"')
    expect(html).not.toContain(t('Run selected case'))
  })
})

// A new single task exposes one required goal and keeps the model controls collapsed.
it('offers one editable goal and separates optional references from task import', async () => {
  const html = await renderToString(createSSRApp(TasksPage))

  expect(html.match(/<textarea\b/g)).toHaveLength(1)
  expect(html).toMatch(/<textarea[^>]*id="single-task-goal"[^>]*required/)
  expect(html).toContain(t('Fill from JSON or PDF'))
  expect(html).toContain(t('Optional'))
  expect(html).toContain('accept=".pdf,.docx,.md"')
  expect(html).not.toMatch(/<details[^>]*class="setup-options[^"]*"[^>]*\bopen/)
})
