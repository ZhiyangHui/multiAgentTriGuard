// Verify the progress shown between worker interruption and durable recovery.
import { effectScope, nextTick, ref } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { request } from '../../api/client'
import { useBatchExecution, watchReportProgress } from './useBatchExecution'

vi.mock('../../api/client', () => ({ request: vi.fn() }))

afterEach(() => {
  vi.unstubAllGlobals()
  vi.resetAllMocks()
  vi.useRealTimers()
})

it('counts an interrupted run only after its terminal state is committed', async () => {
  vi.useFakeTimers()
  const scope = effectScope()
  const slot = {
    number: 1,
    task_id: 'original',
    status: 'needs_review',
    terminal: false,
    recovery_reason: 'model_response_unconfirmed',
    attempts: 1,
    calls_started: 1,
  }

  const stale = { state: 'needs_review', calls_started: 1, remaining: 3, slots: [slot] }
  const finished = { ...stale, state: 'finished', slots: [{ ...slot, terminal: true }] }
  vi.mocked(request).mockResolvedValueOnce(stale).mockResolvedValueOnce(finished)

  try {
    const execution = scope.run(() => useBatchExecution(ref('batch')))!
    await vi.advanceTimersByTimeAsync(0)
    expect(execution.terminalCount.value).toBe(0)
    expect(execution.interruptedSlots.value).toEqual([slot])

    await execution.resume()
    expect(execution.terminalCount.value).toBe(1)
    expect(execution.progress.value?.remaining).toBe(3)
    expect(execution.interruptedSlots.value[0].task_id).toBe('original')
    expect(request).toHaveBeenCalledTimes(2)
  } finally {
    scope.stop()
  }
})


it('updates an open finished report after a review without rerunning the task', async () => {
  vi.useFakeTimers()
  const page = Object.assign(new EventTarget(), { hidden: false })
  vi.stubGlobal('document', page)
  const scope = effectScope()
  const slot = { number: 1, task_id: 'saved-run', status: 'succeeded', terminal: true, result_sequence: 31 }
  const finished = { state: 'finished', slots: [slot] }
  vi.mocked(request).mockResolvedValue(finished)

  try {
    const execution = scope.run(() => useBatchExecution(ref('batch')))!
    await vi.advanceTimersByTimeAsync(0)
    const old = execution.progressKey.value
    await vi.advanceTimersByTimeAsync(30_000)
    expect(execution.progressKey.value).toBe(old)

    const revised = { ...slot, result_sequence: 32 }
    vi.mocked(request).mockResolvedValue({ ...finished, slots: [revised] })
    await vi.advanceTimersByTimeAsync(30_000)
    expect(execution.progressKey.value).not.toBe(old)

    page.hidden = true
    page.dispatchEvent(new Event('visibilitychange'))
    const calls = vi.mocked(request).mock.calls.length
    await vi.advanceTimersByTimeAsync(60_000)
    expect(request).toHaveBeenCalledTimes(calls)
    page.hidden = false
    page.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(0)
    expect(request).toHaveBeenCalledTimes(calls + 1)
    expect(vi.mocked(request).mock.calls.every(([url, init]) =>
      url === '/batches/batch/progress' && !init?.method)).toBe(true)
  } finally {
    scope.stop()
  }
  expect(vi.getTimerCount()).toBe(0)
})

it('retries a lost report read on unchanged progress and stops after success', async () => {
  const scope = effectScope()
  const version = ref('1')
  const progress = ref({})
  let retry = false
  const read = vi.fn()
  try {
    scope.run(() => watchReportProgress(() => version.value, () => progress.value, () => retry, read))
    version.value = '2'
    await nextTick()
    expect(read).toHaveBeenCalledTimes(2)

    retry = true
    progress.value = {}
    await nextTick()
    expect(read).toHaveBeenCalledTimes(3)
    retry = false
    progress.value = {}
    await nextTick()
    expect(read).toHaveBeenCalledTimes(3)
  } finally {
    scope.stop()
  }
})
