// Share saved case judgments between the conclusion and the detailed execution record.
import { onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { useRoute } from 'vue-router'
import type { Task } from '../../types/tasks'
import type { Dossier } from '../../types/evaluation'
import { request } from '../../api/client'

// Both views resolve the same selected review revision and recover older unreviewed cases.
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
      let result = await request<Dossier>('/tasks/' + id + '/evaluation')
      if (token !== reviewRequest || id !== route.params.id) return

      // Older runs can have complete evidence but no review. The server locks the
      // task before filling revision one, so refreshing never supersedes a human decision.
      if (
        result.binding &&
        !result.reviews.length &&
        task.value?.id === id &&
        ['succeeded', 'blocked', 'failed', 'cancelled'].includes(task.value.status)
      ) {
        dossier.value = result
        result = await request<Dossier>('/tasks/' + id + '/initial-review', { method: 'PUT' })
      }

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
