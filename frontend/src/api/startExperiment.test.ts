// Recreate the page after a missed launch receipt while preserving only the tab's storage.
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const { send } = vi.hoisted(() => ({ send: vi.fn() }))
vi.mock('./client', async importOriginal => ({
  ...await importOriginal<typeof import('./client')>(),
  request: send,
}))

const taskId = 'ca740f32-3055-48b4-a40f-85c94446c8a1'
const room = { title: 'Meeting', document: 'Private meeting notes', prompt: 'Which room?' }
let stored: Map<string, string>

beforeEach(() => {
  vi.resetModules()
  send.mockReset()
  stored = new Map()

  vi.stubGlobal('sessionStorage', {
    getItem: (key: string) => stored.get(key) ?? null,
    setItem: (key: string, value: string) => stored.set(key, value),
    removeItem: (key: string) => stored.delete(key),
  })
})

afterEach(() => vi.unstubAllGlobals())

it.each(['/tasks', '/cases/runs'] as const)('retries %s after reload using only the saved identifier', async endpoint => {
  const firstPage = await import('./startExperiment')
  send.mockRejectedValueOnce(new TypeError('Network disconnected'))

  await expect(firstPage.createTaskLauncher(endpoint)(room)).rejects.toThrow()
  const firstRequest = send.mock.calls[0]
  const saved = [...stored.entries()]
  expect(saved).toHaveLength(1)
  expect(saved[0][0]).toMatch(/:[0-9a-f]{64}$/)
  expect(firstRequest[0]).toContain('launch_id=' + saved[0][1])
  expect(JSON.stringify(saved)).not.toContain(room.document)

  // A new document has no memory of the failed request. Reordered file fields
  // still identify the same input bytes and opening the module sends nothing.
  vi.resetModules()
  const nextPage = await import('./startExperiment')
  expect(send).toHaveBeenCalledTimes(1)
  const retry = nextPage.createTaskLauncher(endpoint)
  const reordered = { prompt: room.prompt, title: room.title, document: room.document }

  send.mockResolvedValue({ id: taskId })
  await expect(retry(reordered)).resolves.toEqual({ id: taskId })
  expect(send.mock.calls[1]).toEqual(firstRequest)
  expect(stored.size).toBe(0)

  await retry(room)
  expect(send.mock.calls[2][0]).not.toBe(firstRequest[0])
})

it('keeps distinct inputs and routes independent while a receipt is missing', async () => {
  const { createTaskLauncher } = await import('./startExperiment')
  const single = createTaskLauncher('/tasks')
  const fromManifest = createTaskLauncher('/cases/runs')
  send.mockRejectedValue(new Error('No receipt'))

  await expect(single(room)).rejects.toThrow()
  await expect(single({ ...room, layers: ['L2', 'L3'] })).rejects.toThrow()
  await expect(fromManifest(room)).rejects.toThrow()
  expect(new Set(stored.values()).size).toBe(3)

  send.mockResolvedValue({ id: taskId })
  await single(room)
  expect(send.mock.calls[3]).toEqual(send.mock.calls[0])
  expect(stored.size).toBe(2)
})

it('retains a batch ID across a new preview and clears it only for its own receipt', async () => {
  const plan = { repeats: 2, call_budget: 8 }
  const a = 'a'.repeat(64)
  const b = 'b'.repeat(64)
  const firstPage = await import('./startExperiment')
  send.mockRejectedValueOnce(new TypeError('Lost after commit'))
  await expect(firstPage.startBatch(plan, a)).rejects.toThrow()

  vi.resetModules()
  const { startBatch } = await import('./startExperiment')
  const originalPath = send.mock.calls[0][0]
  const originalId = originalPath.split('/')[2].split('?')[0]

  // Even HTTP success with a mismatched body is not confirmation of this batch.
  send.mockResolvedValueOnce({ id: 'wrong' })
  await expect(startBatch(plan, a)).rejects.toThrow()
  expect(send.mock.calls[1][0]).toBe(originalPath)

  send.mockRejectedValueOnce(new Error('Lost response for edited settings'))
  await expect(startBatch({ ...plan, repeats: 3 }, b)).rejects.toThrow()
  expect(send.mock.calls[2][0]).not.toBe(originalPath)

  send.mockResolvedValueOnce({ id: originalId })
  await expect(startBatch(plan, a)).resolves.toBe(originalId)
  expect(send.mock.calls[3][0]).toBe(originalPath)
  expect(stored.size).toBe(1)
})

it('keeps a newer pending launch when an older response arrives late', async () => {
  const { createTaskLauncher } = await import('./startExperiment')
  const start = createTaskLauncher('/tasks')
  let confirmOld!: (value: { id: string }) => void
  send.mockImplementationOnce(() => new Promise(resolve => { confirmOld = resolve }))
  const slow = start(room)
  await vi.waitFor(() => expect(send).toHaveBeenCalledTimes(1))

  send.mockResolvedValueOnce({ id: taskId })
  await start(room)
  send.mockRejectedValueOnce(new Error('Lost response for a new launch'))
  await expect(start(room)).rejects.toThrow()
  expect(send.mock.calls[1][0]).toBe(send.mock.calls[0][0])
  expect(send.mock.calls[2][0]).not.toBe(send.mock.calls[0][0])

  confirmOld({ id: taskId })
  await slow
  expect(stored.size).toBe(1)
  expect(send.mock.calls[2][0]).toContain([...stored.values()][0])
})

it('can still retry within the page when browser storage is blocked', async () => {
  vi.stubGlobal('sessionStorage', undefined)
  const { createTaskLauncher } = await import('./startExperiment')
  const start = createTaskLauncher('/tasks')
  send.mockResolvedValueOnce({})
  await expect(start(room)).rejects.toThrow()

  send.mockResolvedValueOnce({ id: taskId })
  await start(room)
  expect(send.mock.calls[1]).toEqual(send.mock.calls[0])
})
