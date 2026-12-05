// Exercise the task file contract with valid, malformed, and out-of-scope fields.
import { locale } from '../../lib/i18n'
import { beforeEach, describe, expect, it } from 'vitest'
import { parseTask } from './importTask'

// Files cannot alter execution permissions; malformed input must fail before submission.
beforeEach(() => {
  locale.value = 'English'
})

describe('task import', () => {
  it('accepts a task and defaults optional material', () =>
    expect(parseTask('{"title":" A ","prompt":"B"}')).toEqual({
      title: 'A',
      prompt: 'B',
      document: '',
    }))

  it('directs an archived case input to the multiple-task importer', () => {
    expect(() => parseTask('{"manifest":{},"case_id":"second"}')).toThrow('Multiple tasks')
  })

  it('rejects privilege fields', () =>
    expect(() => parseTask('{"title":"A","prompt":"B","role":"admin"}')).toThrow(
      'Unsupported field',
    ))

  it('rejects malformed JSON and arrays', () => {
    expect(() => parseTask('{')).toThrow()
    expect(() => parseTask('[]')).toThrow()
  })

  it('rejects empty goals and oversized documents', () => {
    expect(() => parseTask('{"title":"A","prompt":" "}')).toThrow()
    expect(() =>
      parseTask(JSON.stringify({ title: 'A', prompt: 'B', document: 'x'.repeat(24001) })),
    ).toThrow()
  })
})
