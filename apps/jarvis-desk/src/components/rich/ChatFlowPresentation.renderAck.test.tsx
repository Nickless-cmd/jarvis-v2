import { cleanup, render, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import type { ContentBlock } from '../../lib/sseProtocol'
import { RenderAckCoordinator } from '../../lib/renderAck'
import { RenderAckContext } from '../../lib/renderAckContext'
import { ChatFlowPresentation } from './ChatFlowPresentation'

const pace = vi.hoisted(() => ({ fn: null as null | ((b: ContentBlock[]) => ContentBlock[]) }))
vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => (pace.fn ? pace.fn(blocks) : blocks) }))
afterEach(() => { cleanup(); pace.fn = null })

const fence = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
const text = `Fixture answer.\n\n${fence}`

it('acknowledges the actual mounted live commentary surface', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:0,start:17,end:text.length})
  const blocks: ContentBlock[] = [{ type:'text', text, phase:'commentary', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:0 }]
  const view = render(<RenderAckContext.Provider value={c}><ChatFlowPresentation blocks={blocks} density="compact" streaming status="working" finalAnswerStarted={false} runId="r" /></RenderAckContext.Provider>)
  expect(view.container.querySelector('.chat-flow-work-details .rv-mellem')).not.toBeNull()
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
})

it('acknowledges an unchanged surface after an unmatched marker and trailing whitespace', async () => {
  const source = `Fixture answer.\n\nEksempel med \`umatchet citat.\n\n${fence}\n`
  const start = source.indexOf(fence)
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:0,start,end:start + fence.length})
  const blocks: ContentBlock[] = [{ type:'text', text:source, phase:'commentary', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:0 }]
  render(<RenderAckContext.Provider value={c}><ChatFlowPresentation blocks={blocks} density="compact" streaming status="working" finalAnswerStarted={false} runId="r" /></RenderAckContext.Provider>)
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
})

it.each([
  { name: 'trimmed leading whitespace', shown: ` ${text}`, turn: 'turn-a' },
  { name: 'different turn', shown: text, turn: 'turn-b' },
])('does not acknowledge $name', ({ shown, turn }) => {
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:0,start:17,end:text.length})
  const blocks: ContentBlock[] = [{ type:'text', text:shown, phase:'commentary', roundKey:'r:round:0', ackTurn:turn, streamIndex:0 }]
  render(<RenderAckContext.Provider value={c}><ChatFlowPresentation blocks={blocks} density="compact" streaming status="working" finalAnswerStarted={false} runId="r" /></RenderAckContext.Provider>)
  expect(send).not.toHaveBeenCalled()
})

it('acknowledges a commentary surface in its actual work-round position', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:1,start:17,end:text.length})
  const blocks: ContentBlock[] = [
    {type:'tool_use', id:'tool', name:'read_file', input:{}, status:'done', roundKey:'r:round:0'},
    {type:'text', text, phase:'commentary', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:1},
  ]
  render(<RenderAckContext.Provider value={c}><ChatFlowPresentation blocks={blocks} density="compact" streaming status="working" finalAnswerStarted={false} runId="r" /></RenderAckContext.Provider>)
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
})

it('acknowledges a surface after leading whitespace, with the server offsets of the raw block text (24/12-2026: answer marker leaves a newline)', async () => {
  const shown = `\n${text}`
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:0,start:18,end:shown.length})
  const blocks: ContentBlock[] = [{ type:'text', text:shown, phase:'commentary', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:0 }]
  render(<RenderAckContext.Provider value={c}><ChatFlowPresentation blocks={blocks} density="compact" streaming status="working" finalAnswerStarted={false} runId="r" /></RenderAckContext.Provider>)
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
})

it('does not acknowledge leading-whitespace text when the offer ignores the shift', () => {
  const shown = `\n${text}`
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:0,start:17,end:text.length})
  const blocks: ContentBlock[] = [{ type:'text', text:shown, phase:'commentary', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:0 }]
  render(<RenderAckContext.Provider value={c}><ChatFlowPresentation blocks={blocks} density="compact" streaming status="working" finalAnswerStarted={false} runId="r" /></RenderAckContext.Provider>)
  expect(send).not.toHaveBeenCalled()
})


// ---- Regression (24/12-2026): tilbuddet følger præsentationen, ikke modtagelsen -------------------------------------------------------

const mount = (c: RenderAckCoordinator, blocks: ContentBlock[], extra: Record<string, unknown> = {}) =>
  render(<RenderAckContext.Provider value={c}><ChatFlowPresentation blocks={blocks} density="compact" streaming status="working" finalAnswerStarted={false} runId="r" {...extra} /></RenderAckContext.Provider>)
const offerFor = (c: RenderAckCoordinator, blockIndex: number, start: number, end: number) =>
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:`s${blockIndex}`,revision:1,nonce:'n',block_index:blockIndex,start,end})

it('early substantial synthesis with a surface, followed by tool calls, is acknowledged while the model keeps working', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  let now = 0
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => now, 'turn-a')
  offerFor(c, 1, 17, text.length)
  now = 15000                                       // præsentationen er forsinket langt ud over 2 s fra tilbuddet
  const blocks: ContentBlock[] = [
    { type:'tool_use', id:'t0', name:'vaelg_flade', input:{}, status:'done', roundKey:'r:round:0' },
    { type:'text', text, phase:'commentary', roundKey:'r:round:1', ackTurn:'turn-a', streamIndex:1 },
    { type:'tool_use', id:'t1', name:'no_reply', input:{}, status:'running', roundKey:'r:round:2' },
  ]
  mount(c, blocks)
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
  expect(c.status(1, 17, text.length, 'turn-a')).toBe('monteret')
})

it('a terminal final-answer surface is acknowledged', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  offerFor(c, 0, 17, text.length)
  const blocks: ContentBlock[] = [{ type:'text', text, phase:'final_answer', delivery:'terminal', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:0 }]
  mount(c, blocks, { finalAnswerStarted: true })
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
})

it('a surface that is not yet presented (paced, or folded in work) is pending/unknown and never reported as render_failed; it is acknowledged when presented', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  offerFor(c, 0, 17, text.length)
  const blocks: ContentBlock[] = [{ type:'text', text, phase:'commentary', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:0 }]
  pace.fn = (b) => b.map((x) => (x.type === 'text' ? { ...x, text: x.text.slice(0, 10) } : x))   // fladen er endnu ikke pacet ud
  const view = mount(c, blocks)
  expect(send).not.toHaveBeenCalled()
  expect(c.status(0, 17, text.length, 'turn-a')).toBe('afventer_praesentation')
  pace.fn = null
  view.rerender(<RenderAckContext.Provider value={c}><ChatFlowPresentation blocks={blocks} density="compact" streaming status="working" finalAnswerStarted={false} runId="r" /></RenderAckContext.Provider>)
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
  expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('rendered')
})

it('a work-lane surface folded away once the final answer started is not mounted: pending, then unknown — never render_failed (visibility ACK is a later extension)', () => {
  vi.useFakeTimers()
  try {
    const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => Date.now(), 'turn-a')
    offerFor(c, 1, 17, text.length)
    const blocks: ContentBlock[] = [
      { type:'tool_use', id:'t0', name:'vaelg_flade', input:{}, status:'done', roundKey:'r:round:0' },
      { type:'text', text, phase:'commentary', roundKey:'r:round:1', ackTurn:'turn-a', streamIndex:1 },
      { type:'text', text:'Fladen ligger ovenfor.', phase:'final_answer', delivery:'terminal', roundKey:'r:round:2' },
    ]
    const view = mount(c, blocks, { finalAnswerStarted: true })
    expect(view.container.querySelector('[class*="flade"]')).toBeNull()          // foldet væk: intet at montere
    expect(c.status(1, 17, text.length, 'turn-a')).toBe('afventer_praesentation')
    c.finish()
    vi.advanceTimersByTime(121_000)
    expect(c.status(1, 17, text.length, 'turn-a')).toBe('ukendt')
    expect(send).not.toHaveBeenCalled()                                           // hverken rendered eller render_failed
  } finally { vi.useRealTimers() }
})


it('a surface block merged with the following transport fragment keeps its render attribution (24/12 Desk-måling: ackTurn gik tabt i fletningen)', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  offerFor(c, 0, 17, text.length)
  const blocks: ContentBlock[] = [
    { type:'text', text, phase:'final_answer', delivery:'terminal', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:0 },
    { type:'text', text:'\n\nTryk på knappen.', phase:'final_answer', delivery:'terminal', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:1 },
  ]
  mount(c, blocks, { finalAnswerStarted: true })
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
})

it('a surface in the APPENDED fragment is acknowledged with offsets local to its own block', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  const prose = 'Her er fladen:\n\n'
  offerFor(c, 1, 0, fence.length)                                    // serveren: fladen er HELE blok 1 (offsets 0..len)
  const blocks: ContentBlock[] = [
    { type:'text', text:prose, phase:'final_answer', delivery:'terminal', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:0 },
    { type:'text', text:fence, phase:'final_answer', delivery:'terminal', roundKey:'r:round:0', ackTurn:'turn-a', streamIndex:1 },
  ]
  mount(c, blocks, { finalAnswerStarted: true })
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
})


it('a committed block that lost ackTurn at message_stop is re-attributed by its blokId and acknowledged after the stream finished', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  c.noteBlock(4, 'blk_live')                                           // strømmen åbnede blokken med serverens blok_id
  offerFor(c, 4, 17, text.length)
  c.finish()                                                            // runtime-terminal
  const committed: ContentBlock[] = [{ type:'text', text, phase:'final_answer', delivery:'terminal', blokId:'blk_live', roundKey:'r:round:0' }]   // ingen ackTurn
  mount(c, committed, { finalAnswerStarted: true })
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
  expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('rendered')
})

it('an unknown or foreign blokId is never attributed', () => {
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  c.noteBlock(4, 'blk_live')
  offerFor(c, 4, 17, text.length)
  mount(c, [{ type:'text', text, phase:'final_answer', delivery:'terminal', blokId:'blk_andet', roundKey:'r:round:0' }], { finalAnswerStarted: true })
  expect(send).not.toHaveBeenCalled()
})
