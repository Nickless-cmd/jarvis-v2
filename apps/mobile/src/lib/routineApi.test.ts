import { getRoutineUpdates } from './apiClient'

const config = { apiBaseUrl: 'https://api.example', authToken: 'token' }

afterEach(() => jest.restoreAllMocks())

it.each([
  {}, { mode: 'legacy' }, { mode: 'scoped', messages: 'bad' },
  { mode: 'scoped', messages: [{ id: 'm', role: 'user', content: 'private', created_at: 'now' }] },
  { mode: 'scoped', messages: [], unexpected: true },
  { mode: 'scoped', messages: [{ id: 'm', role: 'assistant', content: 'ok', created_at: 'now', content_json: [{type: 'tool_result', content: 'secret'}] }] },
])('rejects invalid negotiated capability data: %p', async (value) => {
  global.fetch = jest.fn().mockResolvedValue({ ok: true, status: 200, json: async () => value }) as jest.Mock
  await expect(getRoutineUpdates(config, 'routine-1')).rejects.toThrow()
})

it('rejects an old server 404 rather than treating it as legacy capability', async () => {
  global.fetch = jest.fn().mockResolvedValue({ ok: false, status: 404, json: async () => ({}) }) as jest.Mock
  await expect(getRoutineUpdates(config, 'routine-1')).rejects.toMatchObject({ statusCode: 404 })
})
