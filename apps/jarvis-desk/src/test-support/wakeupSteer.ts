import { act, fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { KADENCE_FRAMES } from '../lib/useRammeReducer'
import * as api from '../lib/api'

// Real view, queue and HTTP serialization. Supply the two discovery shapes
// and capture the POST locally. Nothing here proves backend consumption.
export function wakeupSteer(mount: () => { unmount: () => void }) {
  it.each(['stop', 'brud', 'afsluttet', 'fremmed'])('afgrænser Stop til den viste wakeup efter %s', async mode => {
    const poll = vi.mocked(api.getActiveRunSessions)
    const follow = vi.mocked(api.followRun)
    poll.mockResolvedValue([{ session_id: 's1', run_id: '', status: 'working' }])
    follow.mockClear()
    vi.mocked(api.cancelActiveRun).mockClear()
    vi.mocked(api.cancelRun).mockClear()
    const view = mount()
    try {
      await waitFor(() => expect(follow).toHaveBeenCalled())
      const [, , emit, done] = follow.mock.calls.at(-1)!
      act(() => {
        emit({ type: 'message_start', message: {
          id: '', session_id: 's1', origin: 'wakeup', model: 'm', provider: 'p', lane: 'l',
          usage: { input_tokens: 0, output_tokens: 0 },
        } })
        emit({ type: 'system_event', kind: 'run', payload: {
          run_id: 'wake-42', session_id: mode === 'fremmed' ? 'other' : 's1',
        } })
      })
      if (mode === 'brud') act(() => done('error'))
      if (mode === 'afsluttet') act(() => { emit({ type: 'message_stop' }); done('terminal') })
      const stop = await screen.findByRole('button', { name: 'Stop' })
      fireEvent.click(stop)
      expect(api.cancelActiveRun).not.toHaveBeenCalled()
      if (mode === 'afsluttet' || mode === 'fremmed') {
        expect(stop).toBeDisabled()
        expect(api.cancelRun).not.toHaveBeenCalled()
      } else {
        expect(api.cancelRun).toHaveBeenCalledTimes(1)
        expect(api.cancelRun).toHaveBeenCalledWith(expect.objectContaining({ apiBaseUrl: 'http://t' }), 'wake-42')
      }
    } finally {
      view.unmount()
      poll.mockResolvedValue([])
    }
  })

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
      expect(requests).toHaveLength(1)
      const route = 'http://t/chat/runs/wake-42/steer '
      expect(requests[0]?.startsWith(route)).toBe(true)
      expect(JSON.parse(requests[0]!.slice(route.length))).toEqual({
        content: 'afgræns', idempotency_key: expect.stringMatching(/^send:[a-f0-9-]+$/),
      })
    } finally {
      view.unmount()
      fetchMock.mockRestore()
      poll.mockResolvedValue([])
      host.jarvisDesk = before
    }
  })

  it('binder wakeup-spørgsmål til den aktive tur og isolerer en sen kvittering', async () => {
    const poll = vi.mocked(api.getActiveRunSessions)
    const follow = vi.mocked(api.followRun)
    const steer = vi.mocked(api.steerRun)
    poll.mockResolvedValue([{ session_id: 's1', run_id: '', status: 'working' }])
    follow.mockClear()
    steer.mockClear()
    let view = mount()
    try {
      await waitFor(() => expect(follow).toHaveBeenCalled())
      let emit = follow.mock.calls.at(-1)![2]
      const start = (session_id: string, id: string) => emit({ type: 'message_start', message: {
        id, session_id, origin: 'wakeup', model: 'm', provider: 'p', lane: 'l',
        usage: { input_tokens: 0, output_tokens: 0 },
      } })
      const ask = (question: string) => {
        emit({ type: 'content_block_start', index: 0, content_block: {
          type: 'tool_use', name: 'pause_and_ask', id: 'ask-live', input: {},
        } })
        emit({ type: 'content_block_start', index: 1, content_block: {
          type: 'tool_result', tool_use_id: 'ask-live', status: 'done',
          content: JSON.stringify({ kind: 'pause_and_ask', question, options: ['Fortsæt her'] }),
        } })
      }
      const flushStream = async () => {
        for (let i = 0; i < KADENCE_FRAMES; i++) await new Promise<void>(resolve => requestAnimationFrame(() => resolve()))
      }
      const cards = () => document.querySelectorAll('.pauseask')
      await act(async () => { start('anden', 'udenfor'); ask('Fremmed?'); await flushStream() })
      expect(cards()).toHaveLength(0)
      await act(async () => {
        start('s1', '')
        emit({ type: 'system_event', kind: 'run', payload: { run_id: 'bg-a', origin: 'wakeup' } })
        ask('Første valg?')
        await flushStream()
      })
      expect(cards()).toHaveLength(1)
      expect(document.querySelector('.composer-notices .pauseask')).toHaveTextContent('Første valg?')
      let confirm!: () => void
      steer.mockReturnValueOnce(new Promise<void>(resolve => { confirm = resolve }))
      fireEvent.click(screen.getByRole('button', { name: 'Fortsæt her' }))
      const submit = screen.getByText('Send svar')
      fireEvent.click(submit)
      fireEvent.click(submit)
      expect(steer).toHaveBeenCalledTimes(1)
      expect(steer).toHaveBeenCalledWith(expect.anything(), 'bg-a', 'Fortsæt her', 'ask:ask-live')
      await act(async () => {
        emit({ type: 'message_stop' })
        follow.mock.calls.at(-1)![3]('terminal')
        await flushStream()
      })
      expect(cards()).toHaveLength(0)
      view.unmount()
      follow.mockClear()
      view = mount()
      await waitFor(() => expect(follow).toHaveBeenCalled())
      emit = follow.mock.calls.at(-1)![2]
      await act(async () => { start('s1', 'bg-b'); ask('Andet valg?'); await flushStream() })
      await act(async () => confirm())
      expect(cards()).toHaveLength(1)
      expect(document.querySelector('.composer-notices .pauseask')).toHaveTextContent('Andet valg?')
      expect(screen.getByRole('button', { name: 'Fortsæt her' })).toHaveAttribute('aria-pressed', 'false')
      act(() => follow.mock.calls.at(-1)![3]('terminal'))
      expect(cards()).toHaveLength(0)
      expect(steer).toHaveBeenCalledTimes(1)
    } finally {
      view.unmount()
      poll.mockResolvedValue([])
    }
  })

  it.each(['answer','dismiss'])('wakeup %s efter reconnect', async action => {
    const poll = vi.mocked(api.getActiveRunSessions)
    const follow = vi.mocked(api.followRun)
    const steer = vi.mocked(api.steerRun)
    poll.mockResolvedValue([{ session_id: 's1', run_id: '', status: 'working' }])
    follow.mockClear()
    steer.mockClear()
    const real = await vi.importActual<typeof api>('../lib/api')
    const requests: string[] = []
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (opts?.method === 'POST' && String(url).endsWith('/steer')) {
        requests.push(String(url) + ' ' + String(opts.body))
        return Response.json({ ok:true, queued:true, run_id:'rejoin-'+action })
      }
      return Response.json({})
    })
    const view = mount()
    try {
      await waitFor(() => expect(follow).toHaveBeenCalled())
      let emit = follow.mock.calls.at(-1)![2]
      const start = (session_id: string, id: string) => emit({ type: 'message_start', message: {
        id, session_id, origin: 'wakeup', model: 'm', provider: 'p', lane: 'l',
        usage: { input_tokens: 0, output_tokens: 0 },
      } })
      const ask = (question: string) => {
        emit({ type: 'content_block_start', index: 0, content_block: {
          type: 'tool_use', name: 'pause_and_ask', id: 'ask-live', input: {},
        } })
        emit({ type: 'content_block_start', index: 1, content_block: {
          type: 'tool_result', tool_use_id: 'ask-live', status: 'done',
          content: JSON.stringify({ kind: 'pause_and_ask', question, options: ['Fortsæt her'] }),
        } })
      }
      const flushStream = async () => {
        for (let i = 0; i < KADENCE_FRAMES; i++) await new Promise<void>(resolve => requestAnimationFrame(() => resolve()))
      }
      const cards = () => document.querySelectorAll('.pauseask')
      await act(async () => { start('anden', 'udenfor'); ask('Fremmed?'); await flushStream() })
      expect(cards()).toHaveLength(0)
      await act(async () => {
        start('s1', '')
        emit({ type: 'system_event', kind: 'run', payload: { run_id: 'rejoin-'+action, origin: 'wakeup' } })
        ask('Første valg?')
        await flushStream()
      })
      expect(cards()).toHaveLength(1)
      expect(document.querySelector('.composer-notices .pauseask')).toHaveTextContent('Første valg?')

      act(() => follow.mock.calls.at(-1)![3]('error'))
      expect(cards()).toHaveLength(0)
      await waitFor(() => expect(follow.mock.calls.at(-1)![2]).not.toBe(emit), { timeout: 3500 })
      emit = follow.mock.calls.at(-1)![2]
      await act(async () => {start('s1',''); await flushStream()})
      expect(cards()).toHaveLength(0)
      await act(async () => {
        emit({ type: 'system_event', kind: 'run', payload: { run_id: 'rejoin-'+action, origin: 'wakeup' } })
        ask('Første valg?')
        await flushStream()
      })
      expect(cards()).toHaveLength(1)
      steer.mockImplementationOnce(real.steerRun)
      if(action === 'answer') {
        fireEvent.click(screen.getByRole('button',{name:'Fortsæt her'}))
        fireEvent.click(screen.getByText('Send svar'))
      } else fireEvent.click(document.querySelector('.pauseask-luk')!)
      expect(steer).toHaveBeenCalledTimes(1)
      const content = action === 'answer' ? 'Fortsæt her' : 'Lukket uden svar — fortsæt som du vurderer bedst.'
      expect(steer).toHaveBeenCalledWith(expect.anything(), 'rejoin-'+action, content, 'ask:ask-live')
      await waitFor(() => expect(cards()).toHaveLength(0))
      expect(requests).toEqual(['http://t/chat/runs/rejoin-'+action+'/steer '+
        JSON.stringify({ content, idempotency_key: 'ask:ask-live' })])
    } finally {
      view.unmount()
      fetchMock.mockRestore()
      poll.mockResolvedValue([])
      steer.mockClear()
    }
  })
}
