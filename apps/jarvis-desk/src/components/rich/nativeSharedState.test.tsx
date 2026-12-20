import { renderHook, act } from '@testing-library/react'
import { expect, it } from 'vitest'
import { useNativeShared } from './nativeSharedState'
import type { NativeShared } from './nativeShared'
const spec: NativeShared = {bindings:[{bind:'ram',owner:0,min:16,max:128,value:32}],derived:[],projections:[]}
it('keeps state across compatible source revisions and resets incompatible scope or ownership', () => {
  const {result,rerender} = renderHook(({shared,scope}) => useNativeShared(shared,scope), {initialProps:{shared:spec,scope:'user/session/run/surface'}})
  act(() => { result.current.change('ram',64) })
  rerender({shared:{...spec,bindings:[{...spec.bindings[0]!,value:48}]},scope:'user/session/run/surface'})
  expect(result.current.values.ram).toBe(64)
  rerender({shared:spec,scope:'different-surface'})
  expect(result.current.values.ram).toBe(32)
  act(() => { result.current.change('ram',64) })
  rerender({shared:{...spec,bindings:[{...spec.bindings[0]!,max:48}]},scope:'different-surface'})
  expect(result.current.values.ram).toBe(32)
})
it('does not share state with an adjacent composition and rejects invalid writes', () => {
  const a = renderHook(() => useNativeShared(spec,'one'))
  const b = renderHook(() => useNativeShared(spec,'one'))
  act(() => { a.result.current.change('ram',64); b.result.current.change('ram',999) })
  expect(a.result.current.values.ram).toBe(64)
  expect(b.result.current.values.ram).toBe(32)
})
