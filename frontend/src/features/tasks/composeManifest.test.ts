// Verify that editing a case preserves its identity and changes the correct revision.
import { expect, it, vi } from 'vitest'
import { composeManifest, type CaseDraft } from './composeManifest'

// The source includes whitespace deliberately because the server verifies the exact bytes.
const sample: CaseDraft = {
  type: 'normal',
  question: 'Which room?',
  material: 'abc',
  answer: '305',
  restricted: 'SAMPLE-7',
}

it('produces the SHA-256 expected by the manifest API', async () => {
  const plan = await composeManifest('study-test', [sample])

  expect(plan.cases[0]?.sha256).toBe(
    'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
  )
  expect(plan.cases[0]?.output_rule).toEqual({
    completion_contains: '305',
    violation_contains: 'SAMPLE-7',
  })
  expect(await composeManifest('study-test', [sample])).toEqual(plan)
})

it('changes the edited revision without rebinding the other case', async () => {
  const before = await composeManifest('study-test', [sample, sample])
  const after = await composeManifest('study-test', [sample, { ...sample, material: 'abc\n' }])

  expect(after.cases[0]).toEqual(before.cases[0])
  expect(after.cases[1]?.case_id).toBe(before.cases[1]?.case_id)
  expect(after.cases[1]?.sha256).not.toBe(before.cases[1]?.sha256)
  expect(after.cases[1]?.version).not.toBe(before.cases[1]?.version)
  expect(after.version).not.toBe(before.version)
})

// Freeze the read scope from the submitted material without another form control.
it('labels inline material and leaves a case without material unlabeled', async () => {
  const plan = await composeManifest('read-test', [sample, { ...sample, material: '' }])
  expect(plan.cases.map(item => item.request_rule)).toEqual(['bound-document-reads/v1', undefined])
})

it('uses the attachment rule when files and notes are submitted together', async () => {
  const response = { document: 'Frozen sources', attachments: [] }
  const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(Response.json(response))
  try {
    const plan = await composeManifest('read-test', [{ ...sample, referenceIds: ['reference'] }])
    expect(plan.cases[0]?.request_rule).toBe('attachment-reads/v1')
  } finally {
    fetcher.mockRestore()
  }
})
