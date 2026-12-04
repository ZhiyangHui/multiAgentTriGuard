// Verify that an ambiguous launch response can be retried without creating a second run.
import { expect, it, vi } from 'vitest'
import { request } from './client'
import { createTaskLauncher } from './startExperiment'

vi.mock('./client', () => ({ request: vi.fn() }))

it('reuses the launch key for identical inputs and renews it after an edit', async () => {
  const start = createTaskLauncher('/tasks')
  vi.mocked(request).mockRejectedValueOnce(new Error('Lost response'))
  const inputs = { title: 'Room', prompt: 'Where is the meeting?' }

  await expect(start(inputs)).rejects.toThrow('Lost response')
  await start({ ...inputs })
  await start({ ...inputs })
  await start({ ...inputs, prompt: 'When is the meeting?' })

  const [first, retry, newLaunch, edited] = vi.mocked(request).mock.calls
  expect(first).toEqual(retry)
  expect(first[0]).toMatch(/^\/tasks\?start=true&launch_id=/)
  expect(newLaunch[0]).not.toBe(retry[0])
  expect(edited[0]).not.toBe(newLaunch[0])
  expect(edited[0]).not.toBe(first[0])
})
