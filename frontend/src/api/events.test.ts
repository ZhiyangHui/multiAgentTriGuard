// Verify SSE data frames, heartbeat handling, and invalid payload behavior.
import { describe, expect, it } from 'vitest'
import { parseFrame } from './events'

// Test normal and invalid frame parsing without live connections.
describe('SSE frames', () => {
  // Heartbeats keep the connection alive without producing task events.
  it('ignores heartbeat frames', () => expect(parseFrame(': ping')).toBeNull())

  // Named event data should still expose the correct task sequence.
  it('reads named task events', () =>
    expect(
      parseFrame('id: 1\nevent: task\ndata: {"sequence":1,"kind":"task.queued"}')?.sequence,
    ).toBe(1))

  // Propagate malformed JSON to error handling instead of silently discarding it.
  it('rejects corrupt event payloads', () => expect(() => parseFrame('data: broken')).toThrow())
})
