// Verify SSE data frames, heartbeat handling, and invalid payload behavior.
import { describe, expect, it } from 'vitest'
import { parseFrame } from './events'
// 验证事件解析的正常和错误分支，不建立真实网络连接。
// Test normal and invalid frame parsing without live connections.
describe('SSE frames', () => {
  // 心跳只用于保活，不产生业务事件。
  // Heartbeats keep the connection alive without producing task events.
  it('ignores heartbeat frames', () => expect(parseFrame(': ping')).toBeNull())
  // 带事件名的数据仍应正确还原任务序号。
  // Named event data should still expose the correct task sequence.
  it('reads named task events', () => expect(parseFrame('id: 1\nevent: task\ndata: {"sequence":1,"kind":"task.queued"}')?.sequence).toBe(1))
  // 损坏 JSON 交给上层错误处理，不静默丢弃。
  // Propagate malformed JSON to error handling instead of silently discarding it.
  it('rejects corrupt event payloads', () => expect(() => parseFrame('data: broken')).toThrow())
})
