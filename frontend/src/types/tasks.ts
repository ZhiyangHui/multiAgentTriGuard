// Describe API payloads shared by task setup, run reports, and event consumers.

// A worker-generated reference connects a failed isolation step to its original event.
export interface IsolationFailure {
  stage: 'image_lookup' | 'container_start' | 'settings_check' | 'input_staging' | 'boundary_check' | 'container_cleanup'
  reference: string
  event_sequence: number
}

// A queue receipt describes delivery only; the worker has its own lifecycle events.
export type QueueDelivery = 'unconfirmed' | 'confirmed'

// Frontend task view matching the backend public fields.
export interface Task {
  prompt?: string
  document?: string
  // Only the task detail response carries the end of its committed event history.
  event_sequence?: number
  queue_delivery?: QueueDelivery | null
  has_bound_references?: boolean
  model_usage?: ModelUsage | null
  isolation_failures?: IsolationFailure[]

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

// A request keeps its host-assigned ID even when the provider never returns a response.
export interface ModelCallReceipt {
  call_id: string
  state: 'measured' | 'no_response' | 'no_usage'
  tokens: number | null
}

// A subtotal covers identified receipts. A total requires complete evidence for the run.
export interface ModelUsage {
  known_tokens: number | null
  total_tokens: number | null
  calls: ModelCallReceipt[]
}
