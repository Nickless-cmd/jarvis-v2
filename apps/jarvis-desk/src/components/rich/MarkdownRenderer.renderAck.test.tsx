import { render, cleanup, waitFor, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MarkdownRenderer } from './MarkdownRenderer'
import { RenderAckCoordinator } from '../../lib/renderAck'
import { RenderAckContext } from '../../lib/renderAckContext'

const fence = '```jarvis-ui\n{"type":"callout","tone":"info","title":"Hej","body":"Verden"}\n```'
const text = `😀\n\n${fence}`
afterEach(cleanup)

describe.each([false, true])('mount evidence (Code mode: %s)', bevarBlokke => {
  it('acknowledges an unchanged surface after an unmatched earlier inline marker during streaming', async () => {
    const source = `Fixture answer.\n\nEksempel med \`umatchet citat.\n\n${fence}\n`
    const start = source.indexOf(fence)
    const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
    const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
    c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:2,start,end:start + fence.length})
    render(<RenderAckContext.Provider value={c}><MarkdownRenderer text={source} streaming hale bevarBlokke={bevarBlokke} ackTurn="turn-a" streamIndex={2} /></RenderAckContext.Provider>)
    await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
  })
  it('reports the exact mounted surface in this turn', async () => {
    const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
    const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
    c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:2,start:4,end:text.length})
    render(<RenderAckContext.Provider value={c}><MarkdownRenderer text={text} streaming={false} bevarBlokke={bevarBlokke} ackTurn="turn-a" streamIndex={2} /></RenderAckContext.Provider>)
    await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
  })
  it('does not report a matching span in an older turn', async () => {
    const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
    const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
    c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:2,start:4,end:text.length})
    render(<RenderAckContext.Provider value={c}><MarkdownRenderer text={text} streaming={false} bevarBlokke={bevarBlokke} ackTurn="turn-b" streamIndex={2} /></RenderAckContext.Provider>)
    expect(send).not.toHaveBeenCalled()
  })
})

it('maps split streaming markdown after a non-BMP character', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:2,start:4,end:text.length})
  render(<RenderAckContext.Provider value={c}><MarkdownRenderer text={`${text}\n\nEfter`} streaming={false} hale ackTurn="turn-a" streamIndex={2} /></RenderAckContext.Provider>)
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
})

it('does not acknowledge a surface whose markdown was transformed', () => {
  const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  const changed = '```jarvis-ui {"type":"callout","tone":"info","title":"Hej","body":"Verden"}\n```'
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:2,start:0,end:changed.length})
  render(<RenderAckContext.Provider value={c}><MarkdownRenderer text={changed} streaming={false} ackTurn="turn-a" streamIndex={2} /></RenderAckContext.Provider>)
  expect(send).not.toHaveBeenCalled()
})

it('does not acknowledge a fence completed only by the streaming stabilizer', () => {
  const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  const incomplete = '```jarvis-ui\n{"type":"callout","body":"test"}\n'
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:2,start:0,end:incomplete.length})
  render(<RenderAckContext.Provider value={c}><MarkdownRenderer text={incomplete} streaming ackTurn="turn-a" streamIndex={2} /></RenderAckContext.Provider>)
  expect(send).not.toHaveBeenCalled()
})

it('reports a definitive parser failure for an offered complete fence', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
  const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
  const invalid = '```jarvis-ui\n{"type":"not-a-surface"}\n```'
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:2,start:0,end:invalid.length})
  render(<RenderAckContext.Provider value={c}><MarkdownRenderer text={invalid} streaming={false} ackTurn="turn-a" streamIndex={2} /></RenderAckContext.Provider>)
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
  expect(JSON.parse(send.mock.calls[0]![1].body).outcome).toBe('render_failed')
})

it('shows a truthful unavailable status when late recovery returns 503', async () => {
  const send = vi.fn().mockResolvedValue(new Response(null, {status:503}))
  const c = new RenderAckCoordinator('http://t', 'synthetic-token', 'session', send, () => performance.now(), 'turn')
  const text = '```jarvis-ui\n{"type":"fixture-unsupported"}\n```'
  c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:2,start:0,end:text.length})
  c.finish()
  const view = render(<RenderAckContext.Provider value={c}><MarkdownRenderer text={text} streaming={false} ackTurn="turn" streamIndex={2} /></RenderAckContext.Provider>)
  try { await waitFor(() => expect(screen.getByText('Fladen kunne ikke gendannes. Prøv igen senere.')).toBeTruthy()) }
  finally { view.unmount(); c.close() }
})
