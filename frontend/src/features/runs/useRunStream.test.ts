// Exercise the HTTP reads behind the result summary and its execution record.
import { flushPromises } from '@vue/test-utils'
import { effectScope } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { request } from '../../api/client'
import { streamEvents } from '../../api/events'
import type { Task, TaskEvent } from '../../types/tasks'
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

// Give each simulated response the same committed sequence exposed by the task detail endpoint.
function savedTask(status: string, sequence: number) {
  return { ...snapshot(status, null), event_sequence: sequence }
}

// Record only the lifecycle or observation data needed by the timeline.
function observation(sequence: number, kind = 'monitor.record', status?: string) {
  return { sequence, kind, created_at: '', payload: status ? { status } : {} }
}

it('keeps the current queue receipt during replay and updates it until the worker claims the task', async () => {
  const initial = { ...savedTask('queued', 3), queue_delivery: 'unconfirmed' as const }
  vi.mocked(request).mockResolvedValue(initial)
  let deliver!: (event: TaskEvent) => void
  vi.mocked(streamEvents).mockImplementation(async (_id, _after, signal, receive) => {
    deliver = receive
    await new Promise<void>(resolve => signal.addEventListener('abort', () => resolve(), { once: true }))
  })

  const run = scope.run(() => useRunStream('summary'))!
  await flushPromises()
  deliver({ ...observation(2, 'queue.delivery'), payload: { state: 'confirmed' } })
  expect(run.task.value?.queue_delivery).toBe('unconfirmed')

  deliver({ ...observation(4, 'queue.delivery'), payload: { state: 'confirmed' } })
  expect(run.task.value?.queue_delivery).toBe('confirmed')

  deliver(observation(5, 'task.running', 'running'))
  deliver({ ...observation(6, 'queue.delivery'), payload: { state: 'confirmed' } })
  expect(run.task.value?.status).toBe('running')
  expect(run.task.value?.queue_delivery).toBeNull()
})

it('continues a live run after a clean disconnect and reads its final answer', async () => {
  vi.useFakeTimers()
  const completed = { ...savedTask('succeeded', 4), result: { text: 'Room 402' } }
  vi.mocked(request)
    .mockResolvedValueOnce(savedTask('running', 2))
    .mockResolvedValueOnce(savedTask('running', 2))
    .mockResolvedValueOnce(completed)
  vi.mocked(streamEvents)
    .mockImplementationOnce(async (_id, _after, _signal, receive) => {
      receive(observation(1, 'task.queued', 'queued'))
      receive(observation(2))
    })
    .mockImplementationOnce(async (_id, _after, _signal, receive) => {
      receive(observation(2))
      receive(observation(3))
      receive(observation(4, 'task.succeeded', 'succeeded'))
    })

  const run = scope.run(() => useRunStream('record'))!
  await vi.advanceTimersByTimeAsync(2500)

  expect(vi.mocked(streamEvents).mock.calls.map(call => call[1])).toEqual([0, 2])
  expect(run.events.value.map(event => event.sequence)).toEqual([1, 2, 3, 4])
  expect(run.task.value?.result?.text).toBe('Room 402')
  expect(run.error.value).toBe('')
})

it('finishes a truncated terminal replay, including evidence recorded after cancellation', async () => {
  vi.useFakeTimers()
  vi.mocked(request).mockResolvedValue(savedTask('cancelled', 3))
  vi.mocked(streamEvents)
    .mockImplementationOnce(async (_id, _after, _signal, receive) => {
      receive(observation(1, 'task.running', 'running'))
      receive(observation(2, 'task.cancelled', 'cancelled'))
    })
    .mockImplementationOnce(async (_id, _after, _signal, receive) => {
      receive(observation(3, 'isolation.failure'))
    })

  const run = scope.run(() => useRunStream('record'))!
  await vi.advanceTimersByTimeAsync(2500)

  expect(run.task.value?.status).toBe('cancelled')
  expect(run.events.value.map(event => event.kind)).toEqual(['task.running', 'task.cancelled', 'isolation.failure'])
  expect(vi.mocked(streamEvents).mock.calls.map(call => call[1])).toEqual([0, 2])
  expect(request).toHaveBeenCalledTimes(1)
})

it('keeps confirmed events through an outage and resumes at the same cursor on refresh', async () => {
  vi.useFakeTimers()
  vi.mocked(request).mockResolvedValue(savedTask('failed', 2))
  vi.mocked(streamEvents).mockImplementationOnce(async (_id, _after, _signal, receive) => {
    receive(observation(1))
    throw new Error('lost connection')
  }).mockResolvedValue(undefined)

  const run = scope.run(() => useRunStream('record'))!
  await vi.advanceTimersByTimeAsync(10000)
  expect(run.error.value).not.toBe('')
  expect(run.events.value.map(event => event.sequence)).toEqual([1])

  vi.mocked(streamEvents).mockImplementationOnce(async (_id, _after, _signal, receive) => {
    receive(observation(2, 'task.failed', 'failed'))
  })
  await run.load()

  expect(vi.mocked(streamEvents).mock.lastCall?.[1]).toBe(1)
  expect(run.events.value.map(event => event.sequence)).toEqual([1, 2])
  expect(run.error.value).toBe('')
})

it('continues past three short connections when each delivers new evidence', async () => {
  vi.useFakeTimers()
  vi.mocked(request).mockResolvedValue(savedTask('failed', 5))
  vi.mocked(streamEvents).mockImplementation(async (_id, after, _signal, receive) => {
    receive(observation(after + 1))
  })

  const run = scope.run(() => useRunStream('record'))!
  await vi.advanceTimersByTimeAsync(6000)

  expect(vi.mocked(streamEvents).mock.calls.map(call => call[1])).toEqual([0, 1, 2, 3, 4])
  expect(run.events.value.map(event => event.sequence)).toEqual([1, 2, 3, 4, 5])
  expect(run.error.value).toBe('')
})

it('ignores a queued event replayed against a running snapshot', async () => {
  vi.mocked(request).mockResolvedValue(savedTask('running', 2))
  let finish!: () => void
  vi.mocked(streamEvents).mockImplementation((_id, _after, _signal, receive) => new Promise(resolve => {
    receive(observation(1, 'task.queued', 'queued'))
    finish = resolve
  }))

  const run = scope.run(() => useRunStream('record'))!
  await flushPromises()
  expect(run.task.value?.status).toBe('running')

  // Navigating away while the connection closes must suppress every subsequent read.
  scope.stop()
  finish()
  await flushPromises()
  expect(request).toHaveBeenCalledTimes(1)
})

it('discards late frames from a superseded refresh of the same run', async () => {
  vi.mocked(request).mockResolvedValue(savedTask('failed', 3))
  let deliverStale!: () => void
  vi.mocked(streamEvents)
    .mockImplementationOnce((_id, _after, _signal, receive) => new Promise(resolve => {
      receive(observation(1))
      deliverStale = () => {
        receive(observation(3, 'obsolete.frame'))
        resolve()
      }
    }))
    .mockImplementationOnce(async (_id, _after, _signal, receive) => {
      receive(observation(2))
      receive(observation(3, 'task.failed', 'failed'))
    })

  const run = scope.run(() => useRunStream('record'))!
  await flushPromises()
  await run.load()
  deliverStale()
  await flushPromises()

  expect(vi.mocked(streamEvents).mock.calls.map(call => call[1])).toEqual([0, 1])
  expect(run.events.value.map(event => event.kind)).toEqual(['monitor.record', 'monitor.record', 'task.failed'])
})
