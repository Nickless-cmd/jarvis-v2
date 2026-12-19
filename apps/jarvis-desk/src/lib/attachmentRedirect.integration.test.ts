// @vitest-environment node
import http from 'node:http'
import { afterEach, expect, it } from 'vitest'
import { fetchBlobWithAuth } from './api'

const servers: http.Server[] = []
afterEach(async () => { await Promise.all(servers.splice(0).map((s) => new Promise<void>((resolve) => s.close(() => resolve())))) })
async function start(handler: http.RequestListener): Promise<string> {
  const server = http.createServer(handler)
  servers.push(server)
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  const address = server.address()
  if (!address || typeof address === 'string') throw new Error('test server unavailable')
  return `http://127.0.0.1:${address.port}/`
}

it('does not follow a same-origin response redirect to a different origin', async () => {
  let received = 0
  const destination = await start((_req, res) => { received++; res.end('unexpected') })
  const base = await start((_req, res) => { res.writeHead(302, { Location: destination }); res.end() })
  await expect(fetchBlobWithAuth({ apiBaseUrl: base, authToken: 'test-token' } as never, '/attachments/media/a')).rejects.toThrow()
  expect(received).toBe(0)
})

it('still fetches a valid same-origin attachment', async () => {
  let bearer = ''
  const base = await start((req, res) => { bearer = String(req.headers.authorization || ''); res.end('fixture') })
  const result = await fetchBlobWithAuth({ apiBaseUrl: base, authToken: 'test-token' } as never, '/attachments/media/a')
  expect(await result.text()).toBe('fixture')
  expect(bearer).toBe('Bearer test-token')
})
