// Read durable slot progress and submit a batch only after an explicit operator action.
import { computed, ref, watch, type Ref } from 'vue'
import { request } from '../../api/client'
import type { QueueDelivery } from '../../types/tasks'

// Each persisted row points to the same task across redelivery and server restarts.
interface Execution {
  number: number
  task_id: string
  status: string
  terminal?: boolean
  recovery_reason?: string | null
  attempts: number
  calls_started: number
}

// Remaining calls include the unused portion of the current run's reservation.
interface Progress {
  automatic: boolean
  state: string
  queue_delivery?: QueueDelivery | null
  remaining: number
  calls_started: number
  slots: Execution[]
}

// Watch the route so a slow response cannot populate another plan's table.
export function useBatchExecution(planId: Ref<string | undefined>) {
  const progress = ref<Progress>()
  const submitting = ref(false)
  const readError = ref('')
  const deliveryError = ref('')
  const byNumber = computed(() => new Map(progress.value?.slots.map((slot) => [slot.number, slot])))
  const interruptedSlots = computed(
    () => progress.value?.slots.filter((slot) => slot.status === 'needs_review') ?? [],
  )
  const terminalCount = computed(
    () => progress.value?.slots.filter((slot) =>
      slot.terminal ?? ['succeeded', 'blocked', 'failed', 'cancelled'].includes(slot.status),
    ).length ?? 0,
  )

  let revision = 0

  watch(
    planId,
    (id, _, cleanup) => {
      revision++
      progress.value = undefined
      submitting.value = false
      readError.value = ''
      deliveryError.value = ''

      if (!id) {
        return
      }

      const controller = new AbortController()
      let timer: ReturnType<typeof setTimeout>

      // Poll after each response. Queued slots can change even after the submitting tab closes.
      async function refresh() {
        const version = revision

        try {
          if (!submitting.value) {
            const next = await request<Progress>('/batches/' + id + '/progress', {
              signal: controller.signal,
            })

            if (version === revision) {
              progress.value = next
              readError.value = ''
              if (next.automatic || next.state === 'finished') deliveryError.value = ''
            }
          }
        } catch (error) {
          if (version === revision) {
            readError.value = error instanceof Error ? error.message : String(error)
          }
        } finally {
          if (
            !controller.signal.aborted &&
            !['finished', 'budget_paused'].includes(progress.value?.state ?? '')
          ) {
            timer = setTimeout(refresh, 3000)
          }
        }
      }

      void refresh()
      cleanup(() => {
        revision++
        controller.abort()
        clearTimeout(timer)
      })
    },
    { immediate: true },
  )

  // The server reserves a stable task ID before it attempts queue delivery.
  async function resume() {
    if (!planId.value || submitting.value) {
      return
    }

    const version = ++revision
    submitting.value = true
    deliveryError.value = ''

    try {
      const next = await request<Progress>('/batches/' + planId.value + '/resume', {
        method: 'POST',
      })

      if (version === revision) {
        progress.value = next
      }
    } catch (error) {
      if (version === revision) {
        deliveryError.value = error instanceof Error ? error.message : String(error)
      }
    } finally {
      if (version === revision) {
        submitting.value = false
      }
    }
  }

  return {
    progress,
    submitting,
    readError,
    deliveryError,
    byNumber,
    interruptedSlots,
    terminalCount,
    resume,
  }
}
