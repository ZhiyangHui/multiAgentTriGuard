// Keep one launch key for retries of the same submission after a lost HTTP response.
import type { Task } from '../types/tasks'
import { request } from './client'

// Each mounted form owns its key. Returning to the form starts a new experiment.
export function createTaskLauncher(endpoint: '/tasks' | '/cases/runs') {
  let lastBody = ''
  let launchId = ''

  // Changing the task or settings expresses a new intent and needs a fresh key.
  return async function start(inputs: object) {
    const body = JSON.stringify(inputs)
    if (body !== lastBody) {
      launchId = crypto.randomUUID()
      lastBody = body
    }

    return request<Task>(endpoint + '?start=true&launch_id=' + launchId, {
      method: 'POST',
      body,
    })
  }
}
