// Share saved case judgments between the conclusion and the detailed execution record.
import { onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { useRoute } from 'vue-router'
import type { Task } from '../../types/tasks'
import type { Dossier } from '../../types/evaluation'
import { request } from '../../api/client'

// Both views read the same persisted review. Only the worker fills missing initial reviews.
export function useRunReview(task: Ref<Task | null>) {
  const route = useRoute()
  const dossier = ref<Dossier>()
  const reviewError = ref('')
  let reviewRequest = 0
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
    const token = ++reviewRequest
    reviewError.value = ''

    try {
      const result = await request<Dossier>('/tasks/' + id + '/evaluation')

      if (token === reviewRequest && id === route.params.id) {
        dossier.value = result
      }
    } catch (err) {
      if (token === reviewRequest && id === route.params.id) {
        reviewError.value = String(err)
      }
    } finally {
      if (token === reviewRequest && id === route.params.id) pollIfPending()
    }
  }

  watch(
    () => [task.value?.id, task.value?.status, task.value?.result],
    () => {
      if (task.value) {
        void refreshReview()
      } else {
        reviewError.value = ''
        clearTimeout(poll)
        dossier.value = undefined
        reviewRequest++
      }
    },
  )

  onBeforeUnmount(() => {
    clearTimeout(poll)
    reviewRequest++
  })
  return { dossier, reviewError, refreshReview }
}
