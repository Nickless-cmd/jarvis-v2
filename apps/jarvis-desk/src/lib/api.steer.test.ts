import { afterEach, expect, it, vi } from 'vitest'
import { steerRun } from './api'

afterEach(() => vi.unstubAllGlobals())

it('kræver en positiv køkvittering fra den rigtige tur uden automatisk gensendelse', async () => {
  const request = vi.fn()
  vi.stubGlobal('fetch',request)
  const send = () => steerRun({apiBaseUrl:'http://local',authToken:null},'run','Her')
  for (const ack of [{ok:true,queued:true,run_id:'other'},{ok:true,run_id:'run'},{ok:false,queued:true,run_id:'run'}]) {
    request.mockResolvedValueOnce(new Response(JSON.stringify(ack)))
    await expect(send()).rejects.toThrow()
  }
  request.mockResolvedValueOnce(new Response(JSON.stringify({ok:true,queued:true,run_id:'run'})))
  await expect(send()).resolves.toBeUndefined()
  expect(request).toHaveBeenCalledTimes(4)
})

it('genbruger kun nøglen ved samme afsendelse og adskiller bevidste ens beskeder', async () => {
  const request = vi.fn(async () => Response.json({ok:true,queued:true,run_id:'r'}))
  vi.stubGlobal('fetch',request)
  const cfg = {apiBaseUrl:'http://local',authToken:null}
  const send = (id?: string) => steerRun(cfg,'r','Her',id)
  await send()
  await send()
  await send('ask:one')
  await send('ask:one')
  const bodies = vi.mocked(fetch).mock.calls.map(([, opts]) => JSON.parse(String(opts?.body)))
  expect(bodies).toEqual([
    {content:'Her',idempotency_key:expect.stringMatching(/^send:[a-f0-9-]+$/)},
    {content:'Her',idempotency_key:expect.stringMatching(/^send:[a-f0-9-]+$/)},
    {content:'Her',idempotency_key:'ask:one'}, {content:'Her',idempotency_key:'ask:one'},
  ])
  expect(bodies[0].idempotency_key).not.toBe(bodies[1].idempotency_key)
})
