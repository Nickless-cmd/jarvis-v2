import { getNativePaste, postNativePaste } from './nativePasteApi'
const config = { apiBaseUrl: 'https://example.test/', authToken: 'fixture' } // noqa: literal-credential — fake HTTP fixture, never a real credential
afterEach(() => jest.useRealTimers())
it('posts exact unicode content once and preserves the authenticated server contract', async () => {
  const text = 'æøå 🚀\r\n'.repeat(25)
  global.fetch = jest.fn(async () => ({ ok: true, json: async () => ({ paste_id: 'p', reference: '[paste:p +25 linjer]' }) })) as jest.Mock
  await expect(postNativePaste(config, text)).resolves.toEqual({ paste_id: 'p', reference: '[paste:p +25 linjer]' })
  expect(fetch).toHaveBeenCalledTimes(1)
  expect(fetch).toHaveBeenCalledWith('https://example.test/paste', expect.objectContaining({ method: 'POST', body: JSON.stringify({ text }), headers: { Authorization: 'Bearer fixture', 'Content-Type': 'application/json' } }))
})
it('does not retry forbidden requests or expose the response body', async () => {
  global.fetch = jest.fn(async () => ({ ok: false, status: 403, json: async () => ({ detail: 'private server detail' }) })) as jest.Mock
  await expect(getNativePaste(config, 'p')).rejects.toThrow('Log ind igen')
  expect(fetch).toHaveBeenCalledTimes(1)
})
it('aborts a stalled upload after the bound without resending it', async () => {
  jest.useFakeTimers()
  global.fetch = jest.fn((_url, options) => new Promise((_resolve, reject) => options.signal.addEventListener('abort', () => reject(new Error('aborted'))))) as jest.Mock
  const result = postNativePaste(config, 'body')
  const assertion = expect(result).rejects.toThrow('aborted')
  await jest.advanceTimersByTimeAsync(30000)
  await assertion
  expect(fetch).toHaveBeenCalledTimes(1)
})
