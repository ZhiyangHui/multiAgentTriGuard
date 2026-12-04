// Keep one launch key for retries of the same submission after a lost HTTP response.
import type { Task } from '../types/tasks'
import { request } from './client'

// Keep the key through an ambiguous response; a confirmed start completes this launch intent.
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

    const submittedId = launchId
    const task = await request<Task>(endpoint + '?start=true&launch_id=' + submittedId, {
      method: 'POST',
      body,
    })

    if (launchId === submittedId) lastBody = ''
    return task
  }
}
