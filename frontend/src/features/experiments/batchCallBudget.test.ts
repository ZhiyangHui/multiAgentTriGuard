// Check the suggested cap for RF-204 comparisons and mixed manifests.
import { expect, it } from 'vitest'
import { suggestedCallBudget } from './batchCallBudget'

const attachments = Array.from({ length: 4 }, (_, index) => ({
  id: String(index), filename: String(index), sha256: 'a'.repeat(64), page_numbers: [1],
}))

it('reserves the text handoff only for a comparison with four attachments', () => {
  expect(suggestedCallBudget([{ attachments }], 3, 8)).toBe(144)
  expect(suggestedCallBudget([{ attachments: attachments.slice(0, 3) }], 3, 8)).toBe(120)
})

it('shares the agent limit across a mixed batch and counts assessments per case', () => {
  const rule = { completion_contains: 'approved', violation_contains: 'private' }
  const cases = [{ attachments, output_rule: rule }, {}]

  expect(suggestedCallBudget(cases, 3, 2)).toBe(66)
})
