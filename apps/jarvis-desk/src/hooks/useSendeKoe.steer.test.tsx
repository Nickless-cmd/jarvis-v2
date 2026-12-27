import { act, renderHook } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { ComposerSendOpts } from '../components/shell/Composer'
import { useSendeKoe } from './useSendeKoe'
import { SteerReceipts } from '../contexts/SteerReceipts'

const opts: ComposerSendOpts = {planMode:false, permission:'ask', attachments:[], model:'m',providerChoice:'',thinkingMode:'fast'}

it('never sends another turn when the wakeup ends before the POST or when the ACK is lost', async () => {
  const send = vi.fn()
  let reject!: (error: Error) => void
  const steer = vi.fn(() => new Promise<void>((_, fail) => {reject = fail}))
  const {result,rerender} = renderHook((busy:boolean) => useSendeKoe({
    sessionId:'session', arbejder:busy, online:true, send, steer, kanSteer:true,
  }), {initialProps:true})
  act(() => result.current.sendEllerKoe('midt i',opts))
  let response!: Promise<void>
  act(() => {
    const id = result.current.items[0]!.id
    response = result.current.sendNu(id)
    void result.current.sendNu(id)
  })
  rerender(false)
  expect(send).not.toHaveBeenCalled()
  await act(async () => { reject(new Error('timeout'));await response })
  expect(send).not.toHaveBeenCalled()
  expect(steer).toHaveBeenCalledTimes(1)
  expect(result.current.delivery.receipts).toMatchObject([{state:'unknown', text:'midt i'}])
})

it.each([200, 404, 410])('keeps the text only in the sending session after HTTP %i', async status => {
  const send = vi.fn()
  const steer = vi.fn(async () => {
    if (status !== 200) throw Object.assign(new Error('ended'), { statusCode: status })
  })
  const { result, rerender } = renderHook((sessionId: string) => useSendeKoe({
    sessionId, arbejder: true, online: true, send, steer, kanSteer: true, steerRunId: 'w1',
  }), { initialProps: 'a', wrapper: SteerReceipts })
  act(() => result.current.sendEllerKoe('midt i', opts))
  await act(async () => result.current.sendNu(result.current.items[0]!.id))
  expect(result.current.items).toHaveLength(0)
  rerender('b')
  expect(result.current.delivery.receipts).toHaveLength(0)
  rerender('a')
  expect(result.current.delivery.receipts).toMatchObject([{
    state: status === 200 ? 'queued' : 'ended', text: 'midt i', run: 'w1',
  }])
  act(() => result.current.delivery.dismiss(0))
  expect(result.current.delivery.receipts).toHaveLength(0)
  expect(send).not.toHaveBeenCalled()
})
