// Keep the task snapshot and event stream tied to the run in the current URL.
import { onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { request } from '../../api/client'
import { streamEvents } from '../../api/events'
import { t } from '../../lib/i18n'
import type { Task, TaskEvent } from '../../types/tasks'
import { savedMonitoring } from './report'

// Each mounted report owns one connection. Navigating or refreshing cancels its predecessor.
export function useRunStream(view: 'summary' | 'record') {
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
    task.value = null
    events.value = []
    dispatchFailed.value = route.query.dispatch === 'failed'
    error.value = dispatchFailed.value ? t('Dispatch failed. The task was saved and can be retried.') : ''

    // Remember the last accepted sequence across reconnects within this run.
    let cursor = 0

    // Accept each sequence once, including when the server replays the last event after reconnect.
    function acceptEvent(event: TaskEvent) {
      if (connection.signal.aborted || event.sequence <= cursor) {
        return
      }

      cursor = event.sequence
      events.value.push(event)

      // Historical running events must not overwrite the terminal snapshot we just fetched.
      const currentTask = task.value
      const nextStatus = event.payload.status
      if (
        currentTask &&
        ['queued', 'running'].includes(currentTask.status) &&
        typeof nextStatus === 'string'
      ) {
        task.value = { ...currentTask, status: nextStatus }
      }
    }

    try {
      const initial = await request<Task>(`/tasks/${id}`, { signal: connection.signal })
      if (connection.signal.aborted) {
        return
      }
      task.value = initial

      // A terminal task stores its answer and monitoring in the same committed transition.
      // The record view always needs the timeline. Older summaries rebuild monitoring from events.
      const alreadyFinished = ['succeeded', 'blocked', 'failed', 'cancelled'].includes(initial.status)
      if (view === 'summary' && alreadyFinished && savedMonitoring(initial)) return

      const maxAttempts = 3
      for (let attempt = 1; attempt <= maxAttempts && !connection.signal.aborted; attempt++) {
        try {
          await streamEvents(id, cursor, connection.signal, acceptEvent)

          if (connection.signal.aborted || alreadyFinished) return

          // Runs that finished while the stream was open still need the final answer and metrics.
          const latest = await request<Task>(`/tasks/${id}`, { signal: connection.signal })
          if (!connection.signal.aborted) {
            task.value = latest
          }
          return
        } catch (e) {
          if (connection.signal.aborted) {
            return
          }
          if (attempt === maxAttempts) {
            throw e
          }

          await new Promise((resolve) => setTimeout(resolve, 1000))
        }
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
