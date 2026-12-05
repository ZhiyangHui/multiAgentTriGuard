// Bind retries to the original launch, including after a reload of the same browser tab.
import { t } from '../lib/i18n'
import { sha256 } from '../lib/sha256'
import type { Task } from '../types/tasks'
import { FieldValidationError, HttpError, request } from './client'

// Memory still covers remounts when the browser denies access to tab storage.
const pending = new Map<string, string>()
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const unconfirmed = 'Start could not be confirmed. Retry with the same inputs and settings.'

// A key identifies one submission, not a permanent experiment. Clear it only on confirmation.
async function launch<T>(key: string, send: (id: string) => Promise<T>): Promise<T> {
  let id = pending.get(key)

  try {
    const saved = sessionStorage.getItem(key)
    if (saved && uuid.test(saved)) id = saved
  } catch {
    // Storage can be unavailable in restricted browser sessions.
  }

  id ??= crypto.randomUUID()
  pending.set(key, id)
  try {
    sessionStorage.setItem(key, id)
  } catch {
    // The in-memory key remains valid for retries in this document.
  }

  let result: T
  try {
    result = await send(id)
  } catch (error) {
    // Keep the server's advice for invalid inputs and conflicting revisions.
    if (error instanceof FieldValidationError || (error instanceof HttpError && error.status < 500)) {
      throw error
    }
    throw new Error(t(unconfirmed), { cause: error })
  }

  // A late response for a previous launch must not clear a newer launch's key.
  if (pending.get(key) === id) pending.delete(key)
  try {
    if (sessionStorage.getItem(key) === id) sessionStorage.removeItem(key)
  } catch {
    // The host has confirmed the launch regardless of browser storage availability.
  }

  return result
}

// JSON field order is irrelevant to the host. Preserve array order and source text exactly.
function orderedFields(_key: string, value: unknown): unknown {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return value

  const fields = value as Record<string, unknown>
  return Object.fromEntries(Object.keys(fields).sort().map(name => [name, fields[name]]))
}

// Free-form tasks and imported cases use independent host routes and receipt namespaces.
export function createTaskLauncher(endpoint: '/tasks' | '/cases/runs') {
  // Take a snapshot before hashing so an edit during the digest cannot change the request.
  return async function start(inputs: object) {
    const body = JSON.stringify(inputs, orderedFields)
    const fingerprint = await sha256(body)
    const key = `triguard.launch.v1:${endpoint}:${fingerprint}`

    return launch(key, async id => {
      const task = await request<Task>(endpoint + '?start=true&launch_id=' + id, {
        method: 'POST',
        body,
      })

      if (typeof task?.id !== 'string' || !uuid.test(task.id)) throw new Error('Missing task receipt')
      return task
    })
  }
}

// The server's preview fingerprint already covers the plan inputs and resolved controls.
export function startBatch(plan: object, fingerprint: string): Promise<string> {
  const body = JSON.stringify({ plan, fingerprint })
  const key = 'triguard.launch.v1:/batches:' + fingerprint

  return launch(key, async id => {
    const saved = await request<{ id: string }>('/batches/' + id + '?start=true', {
      method: 'PUT',
      body,
    })

    if (saved?.id !== id) throw new Error('Unexpected batch receipt')
    return id
  })
}
