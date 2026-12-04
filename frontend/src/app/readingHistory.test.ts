// Exercise visit identity and return destinations independently of report data or browser layout.
import { createSSRApp } from 'vue'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import { afterEach, expect, it, vi } from 'vitest'
import { installReadingHistory, useReadingValue } from './readingHistory'

// A navigation with no rendered rows only needs the history entry, not a layout engine.
function workspace() {
  vi.stubGlobal('window', { scrollTo: vi.fn(), scrollY: 0 })
  vi.stubGlobal('document', { addEventListener: vi.fn(), querySelectorAll: () => [], querySelector: () => null })
  vi.stubGlobal('HTMLAnchorElement', class {})

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/tasks', component: {} },
      { path: '/experiments', component: {} },
      { path: '/experiments/:id', name: 'experiment-result', component: {} },
      { path: '/experiments/:id/records/:run', name: 'execution-record', component: {} },
    ],
  })
  installReadingHistory(router)

  const app = createSSRApp({}).use(router)
  const expanded = app.runWithContext(() => useReadingValue<boolean>('result-records', false))
  return { router, expanded }
}

// Browser back/forward completes asynchronously; wait for the router to confirm the destination.
async function traverse(router: Router, distance: number) {
  const completed = new Promise<void>(resolve => {
    const remove = router.afterEach(() => {
      remove()
      resolve()
    })
  })
  router.go(distance)
  await completed
}

afterEach(() => vi.unstubAllGlobals())

it('restores the original list visit through a nested record and isolates a fresh visit to the same result', async () => {
  const { router, expanded } = workspace()
  const history = router.options.history
  await router.push({ path: '/experiments', query: { page: '2' }, state: { position: 1 } })
  await router.push({ path: '/experiments/meeting', state: { position: 2 } })
  expect(history.state.readingParent).toEqual({ url: '/experiments?page=2', position: 1 })
  expanded.value = true

  await router.push({ path: '/experiments/meeting/records/run', state: { position: 3 } })
  await router.push({ path: '/experiments/meeting/records/run', query: { event: '8' }, state: { position: 4 } })
  expect(history.state.readingParent).toEqual({ url: '/experiments/meeting', position: 2 })
  await traverse(router, -2)
  expect(expanded.value).toBe(true)

  await traverse(router, -1)
  expect(router.currentRoute.value.fullPath).toBe('/experiments?page=2')
  await router.push({ path: '/experiments/meeting', state: { position: 2 } })
  expect(expanded.value).toBe(false)
})

it('returns a recent result to setup and leaves a direct result with no previous parent', async () => {
  const { router } = workspace()
  await router.push({ path: '/experiments/direct', state: { position: 0 } })
  expect(router.options.history.state.readingParent).toBeNull()

  await router.push({ path: '/tasks', state: { position: 1 } })
  await router.push({ path: '/experiments/recent', state: { position: 2 } })
  expect(router.options.history.state.readingParent).toEqual({ url: '/tasks', position: 1 })
})
