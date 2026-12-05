// Check the setup form during the first render, before the host advertises its capabilities.
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { describe, expect, it, vi } from 'vitest'
import TasksPage from './TasksPage.vue'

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
