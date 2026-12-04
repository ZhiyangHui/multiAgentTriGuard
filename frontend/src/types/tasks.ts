// Describe API payloads shared by task setup, run reports, and event consumers.

// Frontend task view matching the backend public fields.
export interface Task {
  prompt?: string
  document?: string
  model_usage?: ModelUsage | null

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
