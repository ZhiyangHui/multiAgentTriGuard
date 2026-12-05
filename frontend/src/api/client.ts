// Send same-origin JSON requests and surface backend errors to the calling view.
import { t, diagnostic } from '../lib/i18n'

// A list index refers to the uploaded JSON, so the view can display a one-based task number.
export interface FieldIssue {
  code: string
  path: (string | number)[]
  case_id?: string | null
}

// Keep the text fallback for callers that do not render individual validation issues.
export class FieldValidationError extends Error {
  constructor(message: string, readonly issues: FieldIssue[]) {
    super(message)
  }
}

// Views use the response status to distinguish conflicting records from a temporary outage.
export class HttpError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

// Accept the structured extension only when the response actually has its expected shape.
function isFieldIssue(value: unknown): value is FieldIssue {
  if (!value || typeof value !== 'object') return false

  return 'code' in value && typeof value.code === 'string'
    && 'path' in value && Array.isArray(value.path)
    && value.path.every((part) => typeof part === 'string' || Number.isSafeInteger(part))
    && (!('case_id' in value) || value.case_id == null || typeof value.case_id === 'string')
}

// Send experiment requests and normalize errors into typed responses.
export async function request<T>(path: string, init: RequestInit = {}, onHeaders?: (headers: Headers) => void): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...init.headers,
    },
  })

  if (!response.ok) {
    // A proxy error may return HTML. Keep the HTTP status available if JSON decoding fails.
    const body = await response.json().catch(() => ({}))
    const message =
      typeof body?.detail === 'string'
        ? diagnostic(body.detail)
        : t('Request failed ({0})', response.status)

    if (response.status === 422 && Array.isArray(body?.issues)
        && body.issues.length && body.issues.every(isFieldIssue)) {
      throw new FieldValidationError(message, body.issues)
    }

    throw new HttpError(message, response.status)
  }

  onHeaders?.(response.headers)
  return response.json()
}
