/**
 * 统一附加鉴权信息并处理接口错误，调用方只关心业务响应。
 * Attach authentication and normalize API errors so callers work with typed responses.
 */
export async function request<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api${path}`, { ...init, headers: {
    'Content-Type': 'application/json', Authorization: `Bearer ${token}`, ...init.headers,
  } })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(typeof body.detail === 'string' ? body.detail : `请求失败 (${response.status})`)
  }
  return response.json()
}
