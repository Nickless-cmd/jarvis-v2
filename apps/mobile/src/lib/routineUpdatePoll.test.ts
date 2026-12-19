jest.mock('expo-secure-store', () => { const data = new Map<string, string>(); return { getItemAsync: async (key: string) => data.get(key) ?? null, setItemAsync: async (key: string, value: string) => { data.set(key, value) } } })
import { startRoutineUpdatePoll } from './routineUpdatePoll'

const config = { apiBaseUrl: 'https://example.test', authToken: 'token' }
const tick = () => new Promise((resolve) => setImmediate(resolve))

afterEach(() => { jest.restoreAllMocks(); jest.useRealTimers() })

it.each(['owner', 'member'])('delivers scoped results for %s and clears on revocation', async () => {
  jest.useFakeTimers()
  const delivered = jest.fn(), denied = jest.fn()
  global.fetch = jest.fn()
    .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ mode: 'scoped', messages: [{ id: 'm', role: 'assistant', content: 'result', created_at: 'now' }] }) })
    .mockResolvedValueOnce({ ok: false, status: 403 }) as jest.Mock
  const stop = startRoutineUpdatePoll(config, 'routine-1', delivered, denied)
  await jest.advanceTimersByTimeAsync(0)
  expect(delivered).toHaveBeenCalledWith([{ id: 'm', role: 'assistant', content: 'result', created_at: 'now' }])
  await jest.advanceTimersByTimeAsync(5000)
  expect(denied).toHaveBeenCalledTimes(1)
  stop()
})

it('ignores a stale response after stopping or switching session', async () => {
  let finish!: (value: unknown) => void
  global.fetch = jest.fn(() => new Promise((resolve) => { finish = resolve })) as jest.Mock
  const delivered = jest.fn(), denied = jest.fn()
  const stop = startRoutineUpdatePoll(config, 'routine-1', delivered, denied)
  stop()
  finish({ ok: true, status: 200, json: async () => ({ mode: 'scoped', messages: [{ id: 'm' }] }) })
  await tick()
  expect(delivered).not.toHaveBeenCalled()
  expect(denied).not.toHaveBeenCalled()
})

it('clears state on a missing endpoint', async () => {
  const delivered = jest.fn(), denied = jest.fn()
  global.fetch = jest.fn().mockResolvedValue({ ok: false, status: 404, json: async () => ({}) }) as jest.Mock
  const stop = startRoutineUpdatePoll({ ...config, apiBaseUrl: 'https://old-server.example' }, 'routine-1', delivered, denied)
  await tick()
  expect(delivered).not.toHaveBeenCalled()
  expect(denied).toHaveBeenCalledTimes(1)
  stop()
})

it('clears already delivered results when the endpoint becomes unavailable', async () => {
  jest.useFakeTimers()
  const delivered = jest.fn(), denied = jest.fn()
  global.fetch = jest.fn()
    .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ mode: 'scoped', messages: [{ id: 'm', role: 'assistant', content: 'result', created_at: 'now' }] }) })
    .mockResolvedValueOnce({ ok: false, status: 404, json: async () => ({}) }) as jest.Mock
  const stop = startRoutineUpdatePoll(config, 'routine-1', delivered, denied)
  await jest.advanceTimersByTimeAsync(0)
  await jest.advanceTimersByTimeAsync(5000)
  expect(denied).toHaveBeenCalledTimes(1)
  stop()
})
