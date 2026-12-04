// Decode a streaming UTF-8 response into complete, ordered task events.
import { t } from '../lib/i18n'
import type { TaskEvent } from '../types/tasks'

// Read the data fields from an SSE frame; return null for data-free heartbeats.
export function parseFrame(frame: string): TaskEvent | null {
  const lines = frame.split('\n')
  const data = lines
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).trimStart())
    .join('\n')

  if (!data) {
    return null
  }

  // A malformed cursor must never advance the next request beyond confirmed evidence.
  const event = JSON.parse(data) as TaskEvent
  if (
    !Number.isSafeInteger(event?.sequence) || event.sequence < 1 ||
    typeof event.kind !== 'string' || !event.payload || typeof event.payload !== 'object'
  ) {
    throw new Error(t('Live updates were interrupted. Refresh to continue.'))
  }

  return event
}

// Read task events after a sequence; the caller controls cancellation and reconnection.
export async function streamEvents(
  id: string,
  after: number,
  signal: AbortSignal,
  receive: (event: TaskEvent) => void,
) {
  const response = await fetch(`/api/tasks/${id}/events?after=${after}`, { signal })
  if (!response.ok || !response.body) {
    throw new Error(t('Progress connection failed ({0})', response.status))
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  try {
    while (true) {
      const { value, done } = await reader.read()
      // Network chunks are not event boundaries; retain partial text and decode UTF-8 incrementally.
      buffer += decoder.decode(value, { stream: !done })

      let match: RegExpExecArray | null
      while ((match = /\r?\n\r?\n/.exec(buffer))) {
        const frame = buffer.slice(0, match.index).replace(/\r\n/g, '\n')
        buffer = buffer.slice(match.index + match[0].length)

        const event = parseFrame(frame)
        if (event) {
          receive(event)
        }
      }

      if (done) {
        // An incomplete data frame is unacknowledged, even when the HTTP body ended cleanly.
        if (buffer.split(/\r?\n/).some(line => line.trim() && !line.startsWith(':'))) {
          throw new Error(t('Live updates were interrupted. Refresh to continue.'))
        }
        break
      }
    }
  } catch (error) {
    // Stop reading this response when parsing fails; the next connection owns the retry.
    await reader.cancel().catch(() => {})
    throw error
  } finally {
    // Allow the next connection to acquire its own reader after cancellation or failure.
    reader.releaseLock()
  }
}
