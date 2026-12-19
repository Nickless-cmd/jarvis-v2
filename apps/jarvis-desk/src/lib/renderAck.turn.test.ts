import { describe, expect, it, vi } from 'vitest'
import { initialStreamState, streamReducer } from './streamReducer'
import { RenderAckCoordinator } from './renderAck'

describe('render evidence belongs to a specific client turn', () => {
  it('carries the turn and original stream block index through reducer deltas', () => {
    let state = streamReducer(initialStreamState(), { type: 'system_event', kind: 'client_turn_start', payload: { ackTurn: 'turn-a' } })
    state = streamReducer(state, { type: 'content_block_start', index: 2, content_block: { type: 'text', text: '' } })
    state = streamReducer(state, { type: 'content_block_delta', index: 2, delta: { type: 'text_delta', text: 'hej' } })
    expect(state.blocks[2]).toMatchObject({ ackTurn: 'turn-a', streamIndex: 2, text: 'hej' })
  })
  it('ignores a mounted span from a different turn', () => {
    const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
    const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
    c.offer({type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'c',surface_id:'s',revision:1,nonce:'n',block_index:2,start:5,end:10})
    c.mounted(2, 5, 10, 'turn-b')
    expect(send).not.toHaveBeenCalled()
    c.mounted(2, 5, 10, 'turn-a')
    expect(send).toHaveBeenCalledTimes(1)
  })
  it('discards the previous connection before accepting reconnect offers', () => {
    const send = vi.fn().mockResolvedValue(new Response(null, {status:204}))
    const c = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn-a')
    const offer = {type:'flade_ack_offer',session_id:'session',run_id:'r',connection_id:'old',surface_id:'s',revision:1,nonce:'n',block_index:2,start:5,end:10}
    c.offer(offer)
    c.reconnect()
    c.mounted(2, 5, 10, 'turn-a')
    expect(send).not.toHaveBeenCalled()
    c.offer({...offer, connection_id:'new', nonce:'new-nonce'})
    c.mounted(2, 5, 10, 'turn-a')
    expect(send).toHaveBeenCalledTimes(1)
    expect(JSON.parse(send.mock.calls[0]![1].body).connection_id).toBe('new')
  })
})
