import { streamWidgetLive } from './widgetLive'

it('passes the attachment id and stops on a revoked frame', async () => {
  const read = jest.fn()
    .mockResolvedValueOnce({ value: new TextEncoder().encode('data: {"kilde":"system","instans":"one","type":"revoked","revision":0}\n\n'), done: false })
    .mockResolvedValue({ done: true })
  const fetcher = jest.fn().mockResolvedValue({ ok: true, status: 200, body: { getReader: () => ({ read, releaseLock() {} }) } })
  global.fetch = fetcher as never
  const frames: unknown[] = []
  const statuses: string[] = []
  const stream = streamWidgetLive({ apiBaseUrl: 'https://api.test', authToken: 'token' }, 'system', 'one', r => frames.push(r), s => statuses.push(s), 'attachment-1')
  for (let i = 0; i < 10 && !statuses.includes('revoked'); i++) await new Promise(resolve => setTimeout(resolve, 0))
  expect(statuses).toContain('revoked')
  expect(frames).toEqual([])
  expect(String(fetcher.mock.calls[0][0])).toContain('attachment=attachment-1')
  stream.abort()
})
