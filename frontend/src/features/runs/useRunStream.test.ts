// Exercise the HTTP reads behind the result summary and its execution record.
import { flushPromises } from '@vue/test-utils'
import { effectScope } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { request } from '../../api/client'
import { streamEvents } from '../../api/events'
import type { Task } from '../../types/tasks'
import { readMonitoring } from './report'
import { useRunReview } from './useRunReview'
import { useRunStream } from './useRunStream'

vi.mock('../../api/client', () => ({ request: vi.fn() }))
vi.mock('../../api/events', () => ({ streamEvents: vi.fn() }))
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: 'meeting' }, query: {} }),
  useRouter: () => ({}),
}))

const monitoring = { version: 1, layers: {}, records: [] }
let scope = effectScope()

// Return a fresh snapshot as a second HTTP response would.
function snapshot(status: string, result: Task['result']): Task {
  return {
    id: 'meeting', title: 'Meeting notice', prompt: 'Where?', status, result,
    created_at: '', updated_at: '', error_code: null,
  }
}

// Both production pages read the judgment independently of the event stream.
function openView(view: 'summary' | 'record') {
  return scope.run(() => {
    const run = useRunStream(view)
    return { ...run, ...useRunReview(run.task) }
  })!
}

afterEach(() => {
  scope.stop()
  scope = effectScope()
  vi.useRealTimers()
  vi.resetAllMocks()
})

it.each(['succeeded', 'blocked', 'failed', 'cancelled'])(
  'loads the %s summary from its committed snapshot and judgment', async (status) => {
    vi.mocked(request)
      .mockResolvedValueOnce(snapshot(status, { monitoring }))
      .mockResolvedValueOnce({ reviews: [] })

    const run = openView('summary')
    await flushPromises()

    expect(run.task.value?.status).toBe(status)
    expect(run.dossier.value?.reviews).toEqual([])
    expect(request).toHaveBeenCalledTimes(2)
    expect(streamEvents).not.toHaveBeenCalled()
  },
)

it.each([
  ['record', { monitoring }],
  ['summary', null],
  ['summary', { monitoring: { layers: {} } }],
] as const)('replays required evidence once for %s', async (view, result) => {
  vi.mocked(request)
    .mockResolvedValueOnce(snapshot('succeeded', result))
    .mockResolvedValueOnce({ reviews: [] })
  vi.mocked(streamEvents).mockImplementation(async (_id, _after, _signal, receive) => {
    receive({
      sequence: 7, kind: 'monitor.record', created_at: '',
      payload: { id: 'seven', layer: 'L2', kind: 'authorization', details: {} },
    })
  })

  const run = openView(view)
  await flushPromises()

  expect(run.events.value.map((event) => event.sequence)).toEqual([7])
  if (view === 'summary') {
    expect(readMonitoring(run.task.value, run.events.value)?.records[0]?.id).toBe('seven')
  }
  expect(streamEvents).toHaveBeenCalledTimes(1)
  expect(request).toHaveBeenCalledTimes(2)
})

it('reads the final answer once and polls its independent assessment until settled', async () => {
  vi.useFakeTimers()
  const snapshots = [snapshot('running', null), snapshot('succeeded', { text: 'Room 402', monitoring })]
  const reviews = [null, 'queued', 'complete']
  vi.mocked(request).mockImplementation(async (path) =>
    path.endsWith('/evaluation') ? { assessment_status: reviews.shift() } : snapshots.shift(),
  )
  let finish!: () => void
  vi.mocked(streamEvents).mockImplementation((_id, _after, _signal, receive) => new Promise((resolve) => {
    finish = () => {
      receive({ sequence: 8, kind: 'task.succeeded', created_at: '', payload: { status: 'succeeded' } })
      resolve()
    }
  }))

  const run = openView('summary')
  await vi.advanceTimersByTimeAsync(0)
  finish()
  await vi.advanceTimersByTimeAsync(0)

  expect(run.task.value?.result?.text).toBe('Room 402')
  expect(run.dossier.value?.assessment_status).toBe('queued')
  await vi.advanceTimersByTimeAsync(4500)
  expect(run.dossier.value?.assessment_status).toBe('complete')
  expect(snapshots).toHaveLength(0)
  expect(request).toHaveBeenCalledTimes(5)
})

it('cancels a pending review when the viewer leaves the page', async () => {
  let finishReview!: (value: unknown) => void
  const pending = new Promise((resolve) => { finishReview = resolve })
  vi.mocked(request).mockResolvedValueOnce(snapshot('succeeded', { monitoring })).mockReturnValueOnce(pending)

  const run = openView('summary')
  await flushPromises()
  const signal = vi.mocked(request).mock.calls[1]?.[1]?.signal
  scope.stop()
  finishReview({ assessment_status: 'queued' })
  await flushPromises()

  expect(signal?.aborted).toBe(true)
  expect(run.dossier.value).toBeUndefined()
})
