// Verify SSE data frames, heartbeat handling, and invalid payload behavior.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { parseFrame, streamEvents } from './events'

// Test normal and invalid frame parsing without live connections.
describe('SSE frames', () => {
  // Heartbeats keep the connection alive without producing task events.
  it('ignores heartbeat frames', () => expect(parseFrame(': ping')).toBeNull())

  // Named event data should still expose the correct task sequence.
  it('reads named task events', () =>
    expect(
      parseFrame('id: 1\nevent: task\ndata: {"sequence":1,"kind":"task.queued","payload":{}}')?.sequence,
    ).toBe(1))

  // Propagate malformed JSON to error handling instead of silently discarding it.
  it('rejects corrupt event payloads', () => expect(() => parseFrame('data: broken')).toThrow())
})


// Use browser streams to exercise UTF-8 and incomplete frames across real chunk boundaries.
afterEach(() => vi.unstubAllGlobals())

it('acknowledges complete events before a truncated UTF-8 frame and retries from that sequence', async () => {
  const encoder = new TextEncoder()
  const signal = new AbortController().signal
  const receive = vi.fn()

  // Splitting every byte includes the CRLF separators and a multi-byte source character.
  const complete = 'id: 2\r\ndata: {"sequence":2,"kind":"monitor.record","payload":{"text":"café"}}\r\n\r\n'
  const input = encoder.encode(complete + ': heartbeat\r\ndata: {"sequence":3')
  const truncated = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const byte of input) controller.enqueue(Uint8Array.of(byte))
      controller.close()
    },
  })
  const fetch = vi.fn()
    .mockResolvedValueOnce(new Response(truncated))
    .mockResolvedValueOnce(new Response('id: 3\ndata: {"sequence":3,"kind":"task.failed","payload":{}}\n\n'))
  vi.stubGlobal('fetch', fetch)

  await expect(streamEvents('demo', 1, signal, receive)).rejects.toThrow()
  const last = receive.mock.lastCall![0]
  expect(last.sequence).toBe(2)
  expect(last.payload.text).toBe('café')

  await streamEvents('demo', last.sequence, signal, receive)
  expect(fetch.mock.calls.map(([url]) => url)).toEqual(['/api/tasks/demo/events?after=1', '/api/tasks/demo/events?after=2'])
  expect(receive.mock.calls.map(([event]) => event.sequence)).toEqual([2, 3])
})

it('rejects a missing or invalid sequence before it can become a resume cursor', () => {
  for (const sequence of [null, 0, -1, 1.5, '2']) {
    const frame = 'data: ' + JSON.stringify({ sequence, kind: 'task.queued', payload: {} })
    expect(() => parseFrame(frame)).toThrow()
  }
})
