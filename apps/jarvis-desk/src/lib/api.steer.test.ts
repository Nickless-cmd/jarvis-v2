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
