// Read the worker's final state separately from the security review.
import type { IsolationFailure } from '../../types/tasks'

// Stopped runs can retain multiple failures, including cleanup after a primary error.
export interface RunInterruption {
  status: 'failed' | 'cancelled'
  error_code: string | null
  event_sequence: number | null
  isolation_failures?: IsolationFailure[]
}

// Older reports can establish an explicit stop without naming a cause or event.
export function interruptionOf(slot: { status: string; interruption?: RunInterruption | null }): RunInterruption | null {
  if (slot.interruption) return slot.interruption
  if (slot.status === 'failed' || slot.status === 'cancelled') {
    return { status: slot.status, error_code: null, event_sequence: null } satisfies RunInterruption
  }

  // A recovery label alone cannot distinguish a finished run from a stalled worker.
  return null
}

// Keep the original runtime error visible when the only diagnostic concerns cleanup.
export function diagnosticExplainsStop(code: string | null, failures?: IsolationFailure[]) {
  if (!failures?.length || !code) return false
  if (code === 'sandbox_cleanup_unconfirmed') return true

  return code.startsWith('sandbox_') && failures.some(issue => issue.stage !== 'container_cleanup')
}
