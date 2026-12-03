// Verify the progress shown between worker interruption and durable recovery.
import { effectScope, ref } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { request } from '../../api/client'
import { useBatchExecution } from './useBatchExecution'

vi.mock('../../api/client', () => ({ request: vi.fn() }))

afterEach(() => {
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
