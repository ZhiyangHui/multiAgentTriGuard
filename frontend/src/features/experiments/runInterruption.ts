// Read the worker's final state separately from the security review.
export interface RunInterruption {
  status: 'failed' | 'cancelled'
  error_code: string | null
  event_sequence: number | null
}

// Older reports can establish an explicit stop without naming a cause or event.
export function interruptionOf(slot: { status: string; interruption?: RunInterruption | null }) {
  if (slot.interruption) return slot.interruption
  if (slot.status === 'failed' || slot.status === 'cancelled') {
    return { status: slot.status, error_code: null, event_sequence: null } satisfies RunInterruption
  }

  // A recovery label alone cannot distinguish a finished run from a stalled worker.
  return null
}
