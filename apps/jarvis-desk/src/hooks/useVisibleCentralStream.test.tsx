import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useVisibleCentralStream } from './useVisibleCentralStream'
import { subscribeCentralStream } from '../lib/centralStream'
vi.mock('../lib/centralStream', () => ({ subscribeCentralStream: vi.fn() }))
const cfg = {apiBaseUrl:'http://example', authToken:'x'}
let emit: (e: never) => void
let opened: () => void
const off=vi.fn()
beforeEach(() => {
  vi.useFakeTimers(); off.mockClear()
  Object.defineProperty(document,'visibilityState',{configurable:true,value:'visible'})
  vi.mocked(subscribeCentralStream).mockImplementation((_cfg, cb, _error, onOpen) => { emit=cb; opened=onOpen!; return off })
})
afterEach(() => { vi.useRealTimers(); vi.clearAllMocks() })
describe('Central-stream mens siden ses', () => {
  it('giver besked om faktisk åbning og senere genforbindelse', () => {
    const onOpen=vi.fn(); const {unmount}=renderHook(() => useVisibleCentralStream(cfg,vi.fn(),undefined,undefined,onOpen))
    expect(onOpen).not.toHaveBeenCalled(); act(() => opened()); expect(onOpen).toHaveBeenCalledOnce(); unmount()
  })
  it('samler hændelser og lukker mens vinduet er skjult', () => {
    const onItem=vi.fn(); const onError=vi.fn()
    const {unmount} = renderHook(() => useVisibleCentralStream(cfg,onItem,onError))
    expect(subscribeCentralStream).toHaveBeenCalledTimes(1)
    act(() => { for(let i=0;i<20;i++) emit({kind:String(i)} as never) })
    expect(onItem).toHaveBeenCalledTimes(1)
    act(() => { vi.advanceTimersByTime(1000) })
    expect(onItem).toHaveBeenCalledTimes(2)
    expect(onItem.mock.lastCall?.[0]).toEqual({kind:'19'})
    act(() => { Object.defineProperty(document,'visibilityState',{configurable:true,value:'hidden'}); document.dispatchEvent(new Event('visibilitychange')) })
    expect(off).toHaveBeenCalledTimes(1)
    act(() => { Object.defineProperty(document,'visibilityState',{configurable:true,value:'visible'}); document.dispatchEvent(new Event('visibilitychange')) })
    expect(subscribeCentralStream).toHaveBeenCalledTimes(2)
    unmount(); expect(off).toHaveBeenCalledTimes(2)
  })

  it('kasserer den ventende puls når strømmen afbrydes', () => {
    const onItem = vi.fn(), onError = vi.fn()
    const { unmount } = renderHook(() => useVisibleCentralStream(cfg, onItem, onError))
    act(() => {
      emit({ kind: 'first' } as never)
      emit({ kind: 'pending' } as never)
      vi.mocked(subscribeCentralStream).mock.lastCall?.[2]?.()
      vi.advanceTimersByTime(1000)
    })
    expect(onError).toHaveBeenCalledOnce()
    expect(onItem.mock.calls).toEqual([[{ kind: 'first' }]])
    unmount()
  })
})
