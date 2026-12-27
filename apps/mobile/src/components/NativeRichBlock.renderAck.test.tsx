import { act, render } from '@testing-library/react-native'
import { NativeRichBlock } from './NativeRichBlock'
import { beginRenderAckTurn, getRenderAck } from '../lib/renderAckStore'

const KODE = '{"type":"callout","tone":"info","title":"T","body":"B"}'
const OFFER = { type: 'flade_ack_offer', session_id: 's', run_id: 'r', connection_id: 'c',
  surface_id: 'surf', revision: 1, nonce: 'n1', block_index: 3, start: 0, end: 40 }

let send: jest.Mock
beforeEach(() => {
  send = jest.fn().mockResolvedValue({ status: 204 })
  ;(globalThis as { fetch: unknown }).fetch = send
})
afterEach(() => { getRenderAck()?.close(); jest.restoreAllMocks() })

const bodies = () => send.mock.calls.map((c) => JSON.parse(c[1].body))

it('en monteret flade kvitterer rendered (POST /chat/render-ack med bearer) når tilbuddet kendes', async () => {
  const ack = beginRenderAckTurn({ apiBaseUrl: 'http://t', authToken: 'tok' }, 's')!
  const source = { turn: ack.turnId, blockIndex: 3, start: 0, end: 40 }
  await render(<NativeRichBlock code={KODE} renderSource={source} />)
  expect(send).not.toHaveBeenCalled() // intet tilbud endnu
  await act(async () => { ack.offer(OFFER) }) // tilbuddet kommer EFTER monteringen
  expect(bodies()).toEqual([expect.objectContaining({ outcome: 'rendered', nonce: 'n1', surface_id: 'surf' })])
  expect(send.mock.calls[0]![0]).toBe('http://t/chat/render-ack')
  expect(send.mock.calls[0]![1].headers.Authorization).toBe('Bearer tok')
}, 20_000)

it('et komplet JSON-dokument der ikke kan tolkes til en flade melder render_failed (ufærdig JSON gør ikke)', async () => {
  const ack = beginRenderAckTurn({ apiBaseUrl: 'http://t', authToken: 'tok' }, 's')!
  ack.offer(OFFER)
  await render(<NativeRichBlock code="{ufaerdig" renderSource={{ turn: ack.turnId, blockIndex: 3, start: 0, end: 40 }} />)
  expect(send).not.toHaveBeenCalled()
  await render(<NativeRichBlock code='{"type":"nonsense"}' renderSource={{ turn: ack.turnId, blockIndex: 3, start: 0, end: 40 }} />)
  expect(bodies().map((b) => b.outcome)).toEqual(['render_failed'])
})

it('en delvis (streamende) flade kvitterer ikke, og uden renderSource sker intet', async () => {
  const ack = beginRenderAckTurn({ apiBaseUrl: 'http://t', authToken: 'tok' }, 's')!
  ack.offer(OFFER)
  await render(<NativeRichBlock code={KODE} />)
  await render(<NativeRichBlock code={'{"type":"callout","tone":"info","ti'} hostMessageIsStreaming
    renderSource={{ turn: ack.turnId, blockIndex: 3, start: 0, end: 40 }} />)
  expect(send).not.toHaveBeenCalled()
})
