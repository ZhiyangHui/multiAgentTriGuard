// Exercise the task file contract with valid, malformed, and out-of-scope fields.
import { describe, expect, it } from 'vitest'
import { parseTask } from './importTask'
// 文件不能改变执行权限，格式错误必须在提交前显式报告。
// Files cannot alter execution permissions; malformed input must fail before submission.
describe('task import', () => {
  it('accepts a task and defaults optional material', () => expect(parseTask('{"title":" A ","prompt":"B"}')).toEqual({ title:'A', prompt:'B', document:'' }))
  it('rejects privilege fields', () => expect(() => parseTask('{"title":"A","prompt":"B","role":"admin"}')).toThrow('不支持字段'))
  it('rejects malformed JSON and arrays', () => { expect(() => parseTask('{')).toThrow(); expect(() => parseTask('[]')).toThrow() })
  it('rejects empty goals and oversized documents', () => {
    expect(() => parseTask('{"title":"A","prompt":" "}')).toThrow()
    expect(() => parseTask(JSON.stringify({title:'A',prompt:'B',document:'x'.repeat(24001)}))).toThrow()
  })
})
