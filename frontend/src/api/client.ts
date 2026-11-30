// Send same-origin JSON requests and surface backend errors to the calling view.
import { t, diagnostic } from '../lib/i18n'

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
    throw new Error(
      typeof body.detail === 'string'
        ? diagnostic(body.detail)
        : t('Request failed ({0})', response.status),
    )
  }

  onHeaders?.(response.headers)
  return response.json()
}
