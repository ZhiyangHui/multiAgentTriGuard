// Exercise both importer paths and ensure a rejected example never falls back to the setup defaults.
import { beforeEach, expect, it, vi } from 'vitest'
import { request } from '../../api/client'
import { previewCaseInput } from './previewCaseInput'

vi.mock('../../api/client', () => ({ request: vi.fn() }))

const manifest = { manifest_id: 'rooms', version: '1', cases: [{ case_id: 'first' }, { case_id: 'second' }] }
const controls = { case_id: 'second', model: 'qwen-plus', layers: [], profile: 'case-read-v1' }

beforeEach(() => vi.resetAllMocks())

it('restores the selected case, model and empty layer set without starting a run', async () => {
  const input = { manifest, ...controls }
  vi.mocked(request).mockResolvedValueOnce({ ...controls, can_require_original_image: true })
  expect(await previewCaseInput(input)).toEqual({ manifest, example: controls, canRequireOriginalImage: true })

  expect(request).toHaveBeenCalledExactlyOnceWith('/cases/preview-example?include_image_option=true', {
    method: 'POST', body: JSON.stringify(input),
  })
})

it('keeps ordinary manifests on the existing validation path', async () => {
  vi.mocked(request).mockResolvedValueOnce({})
  expect(await previewCaseInput(manifest)).toEqual({ manifest, example: null, canRequireOriginalImage: false })
  expect(request).toHaveBeenCalledExactlyOnceWith('/cases/validate', {
    method: 'POST', body: JSON.stringify(manifest),
  })
})

it('identifies a results report before sending it to the host as a launch input', async () => {
  await expect(previewCaseInput({ format: 'batch-report/v10', manifest })).rejects.toThrow('This is a results report.')
  expect(request).not.toHaveBeenCalled()
})

it('leaves the example unavailable when the host rejects its model', async () => {
  vi.mocked(request).mockRejectedValueOnce(new Error('model_key_missing'))
  await expect(previewCaseInput({ manifest, ...controls })).rejects.toThrow('model_key_missing')
  expect(request).toHaveBeenCalledTimes(1)
})
