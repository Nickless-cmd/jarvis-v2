import { useEffect } from 'react'
import { act, render, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { StreamProvider } from './StreamContext'
import { useStream } from '../hooks/useStream'
import { BlocksRenderer } from '../components/rich/BlocksRenderer'

const hooks = vi.hoisted(() => ({ current: null as null | { onEvent: (e: unknown) => void; onRenderOffer: (e: unknown) => void; onComplete: () => void } }))
vi.mock('../lib/streamClient', () => ({
  startStream: (_r: unknown, h: typeof hooks.current) => { hooks.current = h; return { abort: vi.fn(), getRunId: () => 'run' } },
  StreamError: class extends Error {},
}))
vi.mock('../lib/api', () => ({
  cancelRun: vi.fn(), approveTool: vi.fn(), denyTool: vi.fn(), followRun: vi.fn(),
  getActiveRunSessions: vi.fn(async () => []), getSession: vi.fn(), hentVentendeGodkendelseOveralt: vi.fn(async () => null),
}))
const fence = '```jarvis-ui\n{"type":"callout","tone":"info","title":"Hej","body":"Verden"}\n```'
function Active() {
  const stream = useStream()
  useEffect(() => { stream.send('hej', {sessionId: 'session'}) }, [])
  return <BlocksRenderer blocks={stream.blocks} density="compact" streaming bevarBlokke />
}

describe('live turn mount acknowledgement', () => {
  it('passes a private offer through reducer into a mounted surface', async () => {
    const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
    vi.stubGlobal('fetch', send)
    const view = render(<StreamProvider config={{apiBaseUrl:'http://t',authToken:'synthetic-token'}}><Active /></StreamProvider>)
    await waitFor(() => expect(hooks.current?.onRenderOffer).toBeTypeOf('function'))
    act(() => {
      hooks.current!.onEvent({type:'message_start',message:{id:'run',model:'m',provider:'p',lane:'l',usage:{input_tokens:0,output_tokens:0}}})
      hooks.current!.onEvent({type:'content_block_start',index:0,content_block:{type:'text',text:''}})
      hooks.current!.onEvent({type:'content_block_delta',index:0,delta:{type:'text_delta',text:fence}})
      hooks.current!.onRenderOffer({type:'flade_ack_offer',session_id:'session',run_id:'run',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:0,start:0,end:fence.length})
    })
    await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
    expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('rendered')
    view.unmount()
    vi.unstubAllGlobals()
  })
})

it('reports a schema failure mounted after the terminal event', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
  vi.stubGlobal('fetch', send)
  const view = render(<StreamProvider config={{apiBaseUrl:'http://t',authToken:'synthetic-token'}}><Active /></StreamProvider>)
  try {
    await waitFor(() => expect(hooks.current?.onRenderOffer).toBeTypeOf('function'))
    const unsupported = '```jarvis-ui\n{"type":"fixture-unsupported"}\n```'
    act(() => {
      hooks.current!.onEvent({type:'message_start',message:{id:'run',model:'m',provider:'p',lane:'l',usage:{input_tokens:0,output_tokens:0}}})
      hooks.current!.onEvent({type:'content_block_start',index:0,content_block:{type:'text',text:''}})
      hooks.current!.onEvent({type:'content_block_delta',index:0,delta:{type:'text_delta',text:unsupported}})
      hooks.current!.onRenderOffer({type:'flade_ack_offer',session_id:'session',run_id:'run',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:0,start:0,end:unsupported.length})
      hooks.current!.onEvent({type:'message_stop'})
      hooks.current!.onComplete()
      expect(send).not.toHaveBeenCalled()
    })
    await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
    expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('render_failed')
  } finally { view.unmount(); vi.unstubAllGlobals() }
})

it('refreshes only the active matching session after a late failure is persisted', async () => {
  const { SessionContext } = await import('./SessionContext')
  const refreshMessages = vi.fn().mockResolvedValue(undefined)
  const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
  vi.stubGlobal('fetch', send)
  const session = {activeId:'session', refreshMessages} as unknown as import('./SessionContext').SessionContextValue
  const view = render(<SessionContext.Provider value={session}><StreamProvider config={{apiBaseUrl:'http://t',authToken:'synthetic-token'}}><Active /></StreamProvider></SessionContext.Provider>)
  try {
    await waitFor(() => expect(hooks.current?.onRenderOffer).toBeTypeOf('function'))
    const unsupported = '```jarvis-ui\n{"type":"fixture-unsupported"}\n```'
    act(() => {
      hooks.current!.onEvent({type:'message_start',message:{id:'run',model:'m',provider:'p',lane:'l',usage:{input_tokens:0,output_tokens:0}}})
      hooks.current!.onEvent({type:'content_block_start',index:0,content_block:{type:'text',text:''}})
      hooks.current!.onEvent({type:'content_block_delta',index:0,delta:{type:'text_delta',text:unsupported}})
      hooks.current!.onRenderOffer({type:'flade_ack_offer',session_id:'session',run_id:'run',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:0,start:0,end:unsupported.length})
      hooks.current!.onEvent({type:'message_stop'})
      hooks.current!.onComplete()
    })
    await waitFor(() => expect(refreshMessages).toHaveBeenCalledTimes(1))
  } finally { view.unmount(); vi.unstubAllGlobals() }
})

it('does not refresh another session if the user switches while the ACK is in flight', async () => {
  const { SessionContext } = await import('./SessionContext')
  const refreshMessages = vi.fn().mockResolvedValue(undefined)
  let finishRequest!: (response: Response) => void
  const send = vi.fn().mockImplementation(() => new Promise<Response>(resolve => { finishRequest = resolve }))
  vi.stubGlobal('fetch', send)
  const makeSession = (activeId: string) => ({activeId, refreshMessages} as unknown as import('./SessionContext').SessionContextValue)
  const wrap = (activeId: string) => <SessionContext.Provider value={makeSession(activeId)}><StreamProvider config={{apiBaseUrl:'http://t',authToken:'synthetic-token'}}><Active /></StreamProvider></SessionContext.Provider>
  const view = render(wrap('session'))
  try {
    await waitFor(() => expect(hooks.current?.onRenderOffer).toBeTypeOf('function'))
    const unsupported = '```jarvis-ui\n{"type":"fixture-unsupported"}\n```'
    act(() => {
      hooks.current!.onEvent({type:'message_start',message:{id:'run',model:'m',provider:'p',lane:'l',usage:{input_tokens:0,output_tokens:0}}})
      hooks.current!.onEvent({type:'content_block_start',index:0,content_block:{type:'text',text:''}})
      hooks.current!.onEvent({type:'content_block_delta',index:0,delta:{type:'text_delta',text:unsupported}})
      hooks.current!.onRenderOffer({type:'flade_ack_offer',session_id:'session',run_id:'run',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:0,start:0,end:unsupported.length})
      hooks.current!.onEvent({type:'message_stop'})
      hooks.current!.onComplete()
    })
    await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
    view.rerender(wrap('other'))
    await act(async () => { finishRequest(new Response(null, {status:204})); await Promise.resolve() })
    expect(refreshMessages).not.toHaveBeenCalled()
  } finally { view.unmount(); vi.unstubAllGlobals() }
})

it.each([
  ['logout', 'http://t', null],
  ['token change', 'http://t', 'new-synthetic-token'],
  ['origin change', 'http://other', 'synthetic-token'],
])('drops an in-flight late ACK on %s', async (_label, nextOrigin, nextToken) => {
  const { SessionContext } = await import('./SessionContext')
  const refreshMessages = vi.fn().mockResolvedValue(undefined)
  let finishRequest!: (response: Response) => void
  const send = vi.fn().mockImplementation(() => new Promise<Response>(resolve => { finishRequest = resolve }))
  vi.stubGlobal('fetch', send)
  const session = {activeId:'session', refreshMessages} as unknown as import('./SessionContext').SessionContextValue
  const wrap = (apiBaseUrl: string, authToken: string | null) => <SessionContext.Provider value={session}><StreamProvider config={{apiBaseUrl,authToken}}><Active /></StreamProvider></SessionContext.Provider>
  const view = render(wrap('http://t', 'synthetic-token'))
  try {
    await waitFor(() => expect(hooks.current?.onRenderOffer).toBeTypeOf('function'))
    const unsupported = '```jarvis-ui\n{"type":"fixture-unsupported"}\n```'
    act(() => {
      hooks.current!.onEvent({type:'message_start',message:{id:'run',model:'m',provider:'p',lane:'l',usage:{input_tokens:0,output_tokens:0}}})
      hooks.current!.onEvent({type:'content_block_start',index:0,content_block:{type:'text',text:''}})
      hooks.current!.onEvent({type:'content_block_delta',index:0,delta:{type:'text_delta',text:unsupported}})
      hooks.current!.onRenderOffer({type:'flade_ack_offer',session_id:'session',run_id:'run',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:0,start:0,end:unsupported.length})
      hooks.current!.onEvent({type:'message_stop'})
      hooks.current!.onComplete()
    })
    await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
    view.rerender(wrap(nextOrigin, nextToken))
    expect(send.mock.calls[0]![1].signal.aborted).toBe(true)
    await act(async () => { finishRequest(new Response(null, {status:204})); await Promise.resolve() })
    expect(refreshMessages).not.toHaveBeenCalled()
  } finally { view.unmount(); vi.unstubAllGlobals() }
})
