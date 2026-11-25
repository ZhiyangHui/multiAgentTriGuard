// Describe API payloads shared by task setup, run reports, and event consumers.

// Frontend task view matching the backend public fields.
export interface Task {
  prompt?: string
  document?: string

  id: string
  title: string
  status: string
  created_at: string
  updated_at: string

  result: Record<string, unknown> | null
  error_code: string | null
}

// Replayable event shape with a sequence that increases within each task.
export interface TaskEvent {
  sequence: number
  kind: string
  payload: Record<string, unknown>
  created_at: string
}
