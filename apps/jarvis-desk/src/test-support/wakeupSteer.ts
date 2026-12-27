import { act, fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import * as api from '../lib/api'

// Real view, queue and HTTP serialization. Supply the two discovery shapes
// and capture the POST locally. Nothing here proves backend consumption.
export function wakeupSteer(mount: () => { unmount: () => void }) {
  it.each(['Desk', 'PWA'])('%s sender en wakeup-styring én gang efter sessionens message_start', async client => {
    const host = window as unknown as { jarvisDesk?: unknown }
    const before = host.jarvisDesk
    host.jarvisDesk = client === 'Desk' ? { vaert: { hostname: async () => 'test' } } : undefined
    const poll = vi.mocked(api.getActiveRunSessions)
    const follow = vi.mocked(api.followRun)
    const run = 'wake-42'
    poll.mockResolvedValue([{ session_id:'s1', run_id:'', status:'working' }])
    follow.mockClear()
    const real = await vi.importActual<typeof api>('../lib/api')
    const requests: string[] = []
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (opts?.method === 'POST' && String(url).endsWith('/steer')) {
        requests.push(String(url) + ' ' + String(opts.body))
        return Response.json({ ok:true, queued:true, run_id:run })
      }
      return Response.json({})
    })
    const view = mount()
    try {
      await waitFor(() => expect(follow).toHaveBeenCalled())
      let emit = follow.mock.calls.at(-1)![2]
      await userEvent.type(screen.getByRole('textbox'), 'afgræns{Enter}')
      const button = screen.getByRole('button', { name:'Send nu til det kørende run' })
      expect(button).toBeDisabled()
      const start = (session_id: string, id = run) => act(() => emit({ type:'message_start', message:{
        id, session_id, origin:'wakeup', model:'m', provider:'p', lane:'l',
        usage:{input_tokens:0,output_tokens:0},
      }}))
      start('another')
      expect(button).toBeDisabled()
      start('s1')
      await waitFor(() => expect(button).toBeEnabled())
      if (client === 'PWA') {
        const done = follow.mock.calls.at(-1)![3]
        act(() => done('error'))
        expect(button).toBeDisabled()
        await waitFor(() => expect(follow.mock.calls.at(-1)![2]).not.toBe(emit), { timeout: 3500 })
        emit = follow.mock.calls.at(-1)![2]
        start('s1', '')
        expect(button).toBeDisabled()
        act(() => emit({ type:'system_event', kind:'run', payload:{ run_id:run, origin:'wakeup' } }))
        await waitFor(() => expect(button).toBeEnabled())
      }
      vi.mocked(api.steerRun).mockImplementationOnce(real.steerRun)
      fireEvent.click(button)
      expect(await screen.findByText(/Modtaget i køen/)).toBeInTheDocument()
      expect(requests).toEqual(['http://t/chat/runs/wake-42/steer {"content":"afgræns"}'])
    } finally {
      view.unmount()
      fetchMock.mockRestore()
      poll.mockResolvedValue([])
      host.jarvisDesk = before
    }
  })
}
