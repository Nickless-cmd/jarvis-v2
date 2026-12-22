import { act, render } from '@testing-library/react-native'
import { Animated, StyleSheet } from 'react-native'
import { NativeRichBlock } from './NativeRichBlock'
import { FLADE_ANKOMST_MS } from '../lib/fladeAnkomst'

/** Fladens ankomst som i desk (`.flade-ankomst`): en flade der lander LIVE glider ind — alt andet står straks. */
const KODE = '{"type":"callout","tone":"info","title":"T","body":"B"}'
const stil = (s: ReturnType<typeof render> extends Promise<infer R> ? R : never) =>
  StyleSheet.flatten(s.getByTestId('flade-ankomst').props.style) as { opacity: unknown; transform: Array<{ translateY: unknown }> }
// Animated.View's stil er allerede løst til tal i testrenderen.
const vaerdi = (v: unknown) => Number(v)

afterEach(() => { jest.useRealTimers(); jest.restoreAllMocks() })

/** De `Animated.timing`-kald der startede, som {toValue, duration}. Den native driver tikker ikke i Jest, så det er STARTEN der måles. */
const timingKald = (spy: jest.SpyInstance) => spy.mock.calls.map((c) => ({ toValue: (c[1] as { toValue: number }).toValue, duration: (c[1] as { duration: number }).duration }))

it('en flade der lander mens beskeden streamer, starter usynlig og glider ind (180 ms, 10 px som desk)', async () => {
  // MUTATION: lad useFladeAnkomst starte på 1 / aldrig kalde timing → fejler.
  const spy = jest.spyOn(Animated, 'timing')
  const s = await render(<NativeRichBlock code={KODE} hostMessageIsStreaming />)
  const foer = stil(s)
  expect(vaerdi(foer.opacity)).toBe(0)
  expect(vaerdi(foer.transform[0]!.translateY)).toBe(10)
  expect(timingKald(spy)).toEqual(expect.arrayContaining([
    { toValue: 1, duration: FLADE_ANKOMST_MS },
    { toValue: 0, duration: FLADE_ANKOMST_MS },
  ]))
  expect(FLADE_ANKOMST_MS).toBe(180)
})

it('en gemt flade (genindlæsning, aflevering fra levende til gemt) står straks på fuld opacitet', async () => {
  const s = await render(<NativeRichBlock code={KODE} />)
  const st = stil(s)
  expect(vaerdi(st.opacity)).toBe(1)
  expect(vaerdi(st.transform[0]!.translateY)).toBe(0)
})

it('en gentegning med nyt indhold animerer ikke igen — kun ankomsten', async () => {
  const spy = jest.spyOn(Animated, 'timing')
  const s = await render(<NativeRichBlock code={KODE} hostMessageIsStreaming />)
  const efterAnkomst = spy.mock.calls.length
  expect(efterAnkomst).toBe(2)
  await act(async () => { s.rerender(<NativeRichBlock code={'{"type":"callout","tone":"info","title":"T2","body":"B2"}'} hostMessageIsStreaming />) })
  expect(spy.mock.calls.length).toBe(efterAnkomst)
})

it('en gemt flade starter ingen animation overhovedet', async () => {
  const spy = jest.spyOn(Animated, 'timing')
  await render(<NativeRichBlock code={KODE} />)
  expect(spy).not.toHaveBeenCalled()
})
