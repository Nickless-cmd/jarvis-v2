import { act, render } from '@testing-library/react-native'
import { Animated, StyleSheet } from 'react-native'
import { NativeRichBlock } from './NativeRichBlock'
import { FLADE_ANKOMST_MS, nulstilAnimerede } from '../lib/fladeAnkomst'

/** Fladens ankomst som i desk (`.flade-ankomst`): en flade der lander LIVE glider ind — alt andet står straks. */
const KODE = '{"type":"callout","tone":"info","title":"T","body":"B"}'
const stil = (s: ReturnType<typeof render> extends Promise<infer R> ? R : never) =>
  StyleSheet.flatten(s.getByTestId('flade-ankomst').props.style) as { opacity: unknown; transform: Array<{ translateY: unknown }> }
// Animated.View's stil er allerede løst til tal i testrenderen.
const vaerdi = (v: unknown) => Number(v)

afterEach(() => { jest.useRealTimers(); jest.restoreAllMocks(); nulstilAnimerede() })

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

import { MessageBubble } from './MessageBubble'
import type { ChatMessage } from '../lib/types'

jest.mock('../state/AuthContext', () => {
  const config = { apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token' }
  return { ...jest.requireActual('../state/AuthContext'), useAuth: () => ({ config }), useAuthOptional: () => ({ config }) }
})

const FLADE = '```jarvis-ui\n{"type":"callout","tone":"info","title":"T","body":"B"}\n```'
const besked = (alderMs: number) => ({
  id: 'a1', role: 'assistant', content: `Her er den:\n\n${FLADE}\n`,
  created_at: new Date(Date.now() - alderMs).toISOString(),
}) as ChatMessage

describe('flade i en GEMT besked (afleveringen ved turens slut)', () => {
  it('en frisk gemt besked: fladen glider ind — det er her den lander, for den levende række viser den ikke', async () => {
    // MUTATION: fjern FladeFriskContext-grenen → fladen står straks, ingen timing → fejler.
    const spy = jest.spyOn(Animated, 'timing')
    await render(<MessageBubble message={besked(2000)} />)
    expect(timingKald(spy)).toEqual(expect.arrayContaining([
      { toValue: 1, duration: FLADE_ANKOMST_MS }, { toValue: 0, duration: FLADE_ANKOMST_MS },
    ]))
  })

  it('en gammel besked (genindlæsning) animerer ikke', async () => {
    const spy = jest.spyOn(Animated, 'timing')
    await render(<MessageBubble message={besked(60 * 60 * 1000)} />)
    expect(timingKald(spy).filter((k) => k.duration === FLADE_ANKOMST_MS)).toEqual([])
  })
})

it('samme flade i serverens afløsende besked glider IKKE ind en gang til', async () => {
  // MUTATION: fjern `animerede`-sættet → serverens version blinker ind igen ~1 s efter → fejler.
  const spy = jest.spyOn(Animated, 'timing')
  await render(<NativeRichBlock code={KODE} hostMessageIsStreaming />)
  const foerste = spy.mock.calls.length
  expect(foerste).toBe(2)
  const s2 = await render(<NativeRichBlock code={KODE} hostMessageIsStreaming />)
  expect(spy.mock.calls.length).toBe(foerste)
  expect(Number(StyleSheet.flatten(s2.getByTestId('flade-ankomst').props.style).opacity)).toBe(1)
})
