import type { TaskEvent } from '../types/tasks'
// Fetch 可携带鉴权请求头，令牌不放在可能被记录的 URL 中。
// Fetch supports bearer headers; credentials are never put into an SSE query string.
/**
 * 读取一帧 SSE 的数据字段；心跳无数据时返回空值。
 * Read the data fields from an SSE frame; return null for data-free heartbeats.
 */
export function parseFrame(frame: string): TaskEvent | null {
  const lines = frame.split('\n')
  const data = lines.filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart()).join('\n')
  if (!data) return null
  return JSON.parse(data) as TaskEvent
}
/**
 * 从指定序号接收任务事件，由调用方控制取消和重连。
 * Read task events after a sequence; the caller controls cancellation and reconnection.
 */
export async function streamEvents(id: string, token: string, after: number, signal: AbortSignal, receive: (event: TaskEvent) => void) {
  const response = await fetch(`/api/tasks/${id}/events?after=${after}`, { signal, headers: { Authorization: `Bearer ${token}` } })
  if (!response.ok || !response.body) throw new Error(`进度连接失败 (${response.status})`)
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      // 网络分块不等于事件边界，保留未完成文本并持续解码 UTF-8。
      // Network chunks are not event boundaries; retain partial text and decode UTF-8 incrementally.
      buffer += decoder.decode(value, { stream: !done })
      let match: RegExpExecArray | null
      while ((match = /\r?\n\r?\n/.exec(buffer))) {
        const frame = buffer.slice(0, match.index).replace(/\r\n/g, '\n')
        buffer = buffer.slice(match.index + match[0].length)
        const event = parseFrame(frame)
        if (event) receive(event)
      }
      if (done) break
    }
  // 无论完成还是异常都释放读取锁，让连接资源可以回收。
  // Release the reader lock on completion or failure so connection resources can be reclaimed.
  } finally { reader.releaseLock() }
}
