import { cleanup, render, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import type { ContentBlock } from '../../lib/sseProtocol'
import { RenderAckCoordinator } from '../../lib/renderAck'
import { RenderAckContext } from '../../lib/renderAckContext'
import { ChatFlowPresentation } from './ChatFlowPresentation'

vi.mock('../../lib/useChatPacedBlocks', () => ({ useChatPacedBlocks: (blocks: ContentBlock[]) => blocks }))
afterEach(cleanup)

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
