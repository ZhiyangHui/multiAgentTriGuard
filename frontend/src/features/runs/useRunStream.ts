// Keep the task snapshot and event stream tied to the run in the current URL.
import { onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { request } from '../../api/client'
import { streamEvents } from '../../api/events'
import { t } from '../../lib/i18n'
import type { Task, TaskEvent } from '../../types/tasks'
import { savedMonitoring } from './report'

// Both result views follow live events. Only the record view always needs the full timeline.
type RunView = 'summary' | 'record'

const terminalStatuses = new Set(['succeeded', 'blocked', 'failed', 'cancelled'])

// A closed HTTP response can mean either a finished replay or an interrupted connection.
function historyComplete(view: RunView, snapshot: Task, cursor: number, cleanEnd = false) {
  if (!terminalStatuses.has(snapshot.status)) return false
  if (view === 'summary' && savedMonitoring(snapshot)) return true

  // Older servers did not expose the latest sequence; they closed the stream at the end of history.
  return snapshot.event_sequence === undefined ? cleanEnd : cursor >= snapshot.event_sequence
}

// Each mounted report owns one connection. Navigating or refreshing cancels its predecessor.
export function useRunStream(view: RunView) {
  const route = useRoute()
  const router = useRouter()
  const task = ref<Task | null>(null)
  const events = ref<TaskEvent[]>([])
  const error = ref('')
  const busy = ref(false)

  // A healthy queued task is already waiting for its worker.
  const dispatchFailed = ref(false)
  let controller: AbortController | undefined

  // Load the addressed run and resume events; ignore stale responses.
  async function load() {
    controller?.abort()
    const connection = new AbortController()
    controller = connection

    const id = String(route.params.id)
    if (task.value?.id !== id) {
      task.value = null
      events.value = []
    }

    dispatchFailed.value = route.query.dispatch === 'failed'
    error.value = dispatchFailed.value ? t('Dispatch failed. The task was saved and can be retried.') : ''

    // Only reuse a cursor when this mounted view still holds the corresponding evidence.
    // A new tab or hard refresh reconstructs the timeline from the server.
    let cursor = events.value.at(-1)?.sequence ?? 0

    // Accept each sequence once, including when the server replays the last event after reconnect.
    function acceptEvent(event: TaskEvent) {
      if (connection.signal.aborted || event.sequence <= cursor) {
        return
      }

      cursor = event.sequence
      events.value.push(event)

      // Older queued events can arrive after the initial snapshot already says running.
      // Only host lifecycle transitions can advance the status during replay.
      const current = task.value
      // The first replay can predate the snapshot. Only a newer queue event can
      // change its receipt, and a worker claim always takes priority.
      if (current?.status === 'queued' && event.kind === 'queue.delivery'
          && event.sequence > (current.event_sequence ?? 0)) {
        const state = event.payload.state
        if (state === 'confirmed' || state === 'unconfirmed') {
          task.value = { ...current, queue_delivery: state }
        }
        return
      }

      const status = event.payload.status
      if (!current || terminalStatuses.has(current.status) || typeof status !== 'string') return
      if (event.kind !== `task.${status}`) return

      if (status === 'running' || terminalStatuses.has(status)) {
        task.value = { ...current, status, queue_delivery: null }
      }
    }

    // Keep the last server snapshot separate from the status inferred from a live event.
    // A terminal event alone does not carry the answer, usage or later diagnostic records.
    async function readSnapshot() {
      const latest = await request<Task>(`/tasks/${id}`, { signal: connection.signal })
      if (!connection.signal.aborted) task.value = latest
      return latest
    }

    try {
      let snapshot = await readSnapshot()
      let stalledAttempts = 0

      while (!connection.signal.aborted && !historyComplete(view, snapshot, cursor)) {
        const previousCursor = cursor
        let cleanEnd = false

        try {
          await streamEvents(id, cursor, connection.signal, acceptEvent)
          cleanEnd = true
        } catch {
          // A truncated frame or network failure leaves the last complete event available for retry.
        }
        if (connection.signal.aborted) return

        if (!terminalStatuses.has(snapshot.status)) {
          // The run may have finished while the connection was down.
          try {
            snapshot = await readSnapshot()
          } catch {
            // Keep the confirmed snapshot and retry within the same interruption budget.
          }
        }
        if (connection.signal.aborted || historyComplete(view, snapshot, cursor, cleanEnd)) return

        // Long histories may need several connections. Count only consecutive attempts
        // that delivered nothing new, including clean disconnects and duplicate frames.
        stalledAttempts = cursor > previousCursor ? 0 : stalledAttempts + 1
        if (stalledAttempts >= 3) throw new Error(t('Live updates were interrupted. Refresh to continue.'))

        await new Promise(resolve => setTimeout(resolve, 1000))
      }
    } catch (e) {
      if (!connection.signal.aborted) {
        error.value = e instanceof Error ? e.message : t('Could not read the run')
      }
    }
  }

  // Cancel or redispatch this run and reload server-confirmed state.
  async function operate(kind: 'cancel' | 'dispatch') {
    if (!task.value || busy.value) {
      return
    }

    const currentId = task.value.id
    busy.value = true

    try {
      await request(`/tasks/${currentId}/${kind}`, { method: 'POST' })
      if (controller?.signal.aborted || route.params.id !== currentId) return

      if (dispatchFailed.value) {
        const { dispatch, ...query } = route.query
        await router.replace({ query, hash: route.hash })
      }
      void load()
    } catch (e) {
      error.value = e instanceof Error ? e.message : t('Operation failed')
    } finally {
      busy.value = false
    }
  }

  // Direct links and refreshes do not depend on setup-page state.
  watch(
    () => route.params.id,
    () => {
      void load()
    },
    { immediate: true },
  )
  onScopeDispose(() => controller?.abort())

  return { task, events, error, busy, load, operate, dispatchFailed }
}
