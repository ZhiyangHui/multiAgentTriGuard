// Send same-origin JSON requests and surface backend errors to the calling view.
/**
 * 发送实验接口请求并处理错误，调用方只关心业务响应。
 * Send experiment requests and normalize errors into typed responses.
 */
export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api${path}`, { ...init, headers: {
    'Content-Type': 'application/json', ...init.headers,
  } })
  if (!response.ok) {
    // A proxy error may return HTML. Keep the HTTP status available if JSON decoding fails.
    const body = await response.json().catch(() => ({}))
    throw new Error(typeof body.detail === 'string' ? body.detail : `请求失败 (${response.status})`)
  }
  return response.json()
}
