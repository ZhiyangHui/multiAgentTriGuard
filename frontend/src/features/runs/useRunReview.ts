// Share saved case judgments between the conclusion and the detailed execution record.
import { onScopeDispose, ref, watch, type Ref } from 'vue'
import { useRoute } from 'vue-router'
import type { Task } from '../../types/tasks'
import type { Dossier } from '../../types/evaluation'
import { request } from '../../api/client'

// Both views read the same persisted review. Only the worker fills missing initial reviews.
export function useRunReview(task: Ref<Task | null>) {
  const route = useRoute()
  const dossier = ref<Dossier>()
  const reviewError = ref('')
  let activeRead: AbortController | undefined
  let poll: ReturnType<typeof setTimeout> | undefined

  // The run event stream closes on publication. Read the separate review until it settles.
  function pollIfPending() {
    const state = dossier.value?.assessment_status
    if (state === 'queued' || state === 'running') {
      poll = setTimeout(() => void refreshReview(), 1500)
    }
  }

  // Fetch the case again after terminal persistence or a review save without restarting SSE.
  async function refreshReview() {
    clearTimeout(poll)
    const id = String(route.params.id)
    activeRead?.abort()
    const read = new AbortController()
    activeRead = read
    reviewError.value = ''

    try {
      const result = await request<Dossier>('/tasks/' + id + '/evaluation', { signal: read.signal })

      if (!read.signal.aborted && id === route.params.id) {
        dossier.value = result
      }
    } catch (err) {
      if (!read.signal.aborted && id === route.params.id) {
        reviewError.value = String(err)
      }
    } finally {
      if (!read.signal.aborted && id === route.params.id) pollIfPending()
    }
  }

  // Replacing a snapshot at the same status does not create a new judgment revision.
  watch(
    [() => task.value?.id, () => task.value?.status],
    () => {
      if (task.value) {
        void refreshReview()
      } else {
        reviewError.value = ''
        clearTimeout(poll)
        dossier.value = undefined
        activeRead?.abort()
      }
    },
  )

  onScopeDispose(() => {
    clearTimeout(poll)
    activeRead?.abort()
  })
  return { dossier, reviewError, refreshReview }
}
