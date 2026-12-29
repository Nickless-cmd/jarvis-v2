import { act, renderHook, waitFor } from '@testing-library/react-native'
import { useNativePastes } from './useNativePastes'

// Lageret er en Map i hukommelsen: testen maaler HVAD der naar lageret og
// hvornår — ikke kryptering/disk, som nativePasteDisk.test.ts daekker.
jest.mock('./nativePasteDisk', () => {
  const texts = new Map<string, string>()
  const store = {
    draft: jest.fn(async () => []),
    moveDraft: jest.fn(async (from: string, to: string) => {
      texts.set(to, texts.get(from) ?? '')
      texts.delete(from)
    }),
    uncertain: jest.fn(async () => false),
    text: jest.fn(async (key: string) => texts.get(key) ?? ''),
    edit: jest.fn(async (key: string, text: string) => { texts.set(key, text) }),
  }
  return { nativePasteStore: jest.fn(async () => store), __texts: texts }
})
jest.mock('./nativePasteStore', () => ({
  largePaste: (text: string) => text.length > 2000,
  hasNativeMarker: (text: string) => /\[Indsat [a-f0-9]{1,12}/.test(text),
}))
jest.mock('./nativePasteApi', () => ({ postNativePaste: jest.fn() }))

const { __texts: texts } = jest.requireMock('./nativePasteDisk') as { __texts: Map<string, string> }
const config = { apiBaseUrl: 'https://api.example.dk', authToken: 't', localUserId: 'u1' }

async function mount(key = 'session-a') {
  const h = await renderHook((props: { key: string }) => useNativePastes(config, props.key), { initialProps: { key } })
  await waitFor(() => expect(h.result.current.busy).toBe(false))
  return h
}

beforeEach(() => { texts.clear() })

it('holder interne fejl og kladdedata ude af skrivefeltet', async () => {
  const { nativePasteStore } = jest.requireMock('./nativePasteDisk')
  const failure = new Error('[fromCombined] private-test-value\n at native')
  nativePasteStore.mockRejectedValueOnce(failure)
  const h = await mount()
  expect(h.result.current.error).toBe('Kladden kunne ikke åbnes. Prøv at åbne samtalen igen.')
  expect(h.result.current.document).toBeNull()
  nativePasteStore.mockRejectedValueOnce(failure)
  await act(async () => { await h.result.current.capture('x'.repeat(2200)) })
  expect(h.result.current.error).toContain('skrivefeltet')
  expect(h.result.current.error).not.toContain('private-test-value')
})

it('afvist afsendelse inden 400 ms + session-skift taber ikke kladden', async () => {
  const h = await mount()
  const tekst = 'halvskrevet besked der ikke maa forsvinde'
  await act(async () => { await h.result.current.edit(tekst) })
  // Debouncen har ikke flushet endnu: lageret har intet, pendingDraft er
  // den eneste kopi. Det er praecis vinduet fundet rammer.
  expect(texts.get('session-a')).toBeUndefined()

  let fejl: unknown = null
  await act(async () => {
    try { await h.result.current.send(tekst, async () => { throw new Error('afvist af serveren') }) }
    catch (e) { fejl = e }
  })
  expect(fejl).toBeInstanceOf(Error)

  // Skift session med det samme: cleanup-flush skal redde kladden til den
  // GAMLE sessions noegle, ikke den nye.
  await h.rerender({ key: 'session-b' })
  await waitFor(() => expect(texts.get('session-a')).toBe(tekst))
  expect(texts.get('session-b')).toBeUndefined()
})

it('afvist afsendelse flusher kladden efter debouncen uden session-skift', async () => {
  const h = await mount()
  const tekst = 'stadig min kladde'
  await act(async () => { await h.result.current.edit(tekst) })
  await act(async () => {
    await expect(h.result.current.send(tekst, async () => { throw new Error('afvist') })).rejects.toThrow('afvist')
  })
  await waitFor(() => expect(texts.get('session-a')).toBe(tekst), { timeout: 2000 })
})

it('lykket afsendelse forbruger kladden — den genopstaar ikke ved session-skift', async () => {
  const h = await mount()
  const tekst = 'sendt besked'
  await act(async () => { await h.result.current.edit(tekst) })
  await act(async () => { await h.result.current.send(tekst, async () => undefined) })
  await h.rerender({ key: 'session-b' })
  // Vent forbi debouncen: en overlevende pendingDraft/timer ville have
  // skrevet den sendte tekst tilbage som kladde her.
  await act(async () => { await new Promise(r => setTimeout(r, 500)) })
  expect(texts.get('session-a')).toBe('')
})

it('flytter også en netop skrevet kladde før første vedhæftning', async () => {
  const h = await renderHook((key: string) => useNativePastes(config, key, key === 'fresh' ? '_new' : undefined), { initialProps: '_new' })
  await waitFor(() => expect(h.result.current.busy).toBe(false))
  await act(async () => h.result.current.edit('Kan du se det her?'))
  await h.rerender('fresh')
  await waitFor(() => expect(h.result.current.document).toBe('Kan du se det her?'))
  expect(texts.get('_new')).toBeUndefined()
  await h.unmount()
})
