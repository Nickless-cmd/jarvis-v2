import { useState } from 'react'
import { act, fireEvent, render, waitFor } from '@testing-library/react-native'
import { AccessibilityInfo, StyleSheet, Text } from 'react-native'
import { CompanionReply, ConversationContext } from './Conversation'
import { Composer } from '../components/Composer'
import { CompanionFrame, useCompanion, profileIntro } from './Companion'
import { latestWeather, weatherIntro } from './weather'
import type { ChatMessage } from '../lib/types'

jest.mock('react-native-safe-area-context', () => ({
  useSafeAreaInsets: () => ({ bottom: 0, top: 0, left: 0, right: 0 }),
}))
jest.mock('../lib/permissionRequests', () => ({
  alleredeGivneTilladelser: jest.fn(async () => []),
  bedOmTilladelse: jest.fn(),
}))
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async () => null),
  setItemAsync: jest.fn(async () => {}),
}))
jest.mock('expo-crypto', () => ({
  CryptoDigestAlgorithm: { SHA256: 'sha256' },
  digestStringAsync: jest.fn(async () => 'key'),
}))

const now = Date.now()
const sample = {
  status: 'ok',
  city: 'Svendborg, DK',
  temp_c: 4.8,
  feels_like_c: 0.4,
  hourly: [
    { time: '2026-12-27 13:00', temp_c: 5.2 },
    { time: 'oops', temp_c: 3 },
  ],
}
function event(raw: unknown = sample): ChatMessage {
  return {
    role: 'assistant',
    id: 'a',
    content: '',
    created_at: new Date(now).toISOString(),
    content_json: JSON.stringify([
      { type: 'tool_use', name: 'get_weather', id: '1' },
      { type: 'tool_result', tool_use_id: '1', result: raw },
    ]),
  }
}
it('uses only recent paired weather results from the assistant and parses local time', () => {
  expect(latestWeather([event()], now)).toMatchObject({
    city: 'Svendborg',
    feels: 0.4,
    hours: [{ time: '13', value: 5.2 }],
  })
  expect(latestWeather([event()], now + 3600000)).toBeNull()
  expect(latestWeather([event()], now - 100)).toBeNull()
  expect(latestWeather([{ ...event(), role: 'user' }], now)).toBeNull()
  expect(latestWeather([event({ ...sample, units: 'imperial' })], now)).toBeNull()
  expect(latestWeather([event('{clipped')], now)).toBeNull()
  expect(latestWeather([event({ ...sample, status: 'error' })], now)).toBeNull()
})

const send = jest.fn(),
  action = jest.fn(),
  mode = jest.fn()
function Host({
  posts,
  showAnswer = false,
  messages = [],
  busy = false,
  code = false,
}: {
  showAnswer?: boolean
  posts?: import('../lib/apiClient').Notifikation[]
  messages?: ChatMessage[]
  busy?: boolean
  code?: boolean
}) {
  const state = useCompanion(null, true)
  const [insert, setInsert] = useState({ tekst: '', n: 0 })
  const last = messages.at(-1)
  return (
    <>
      <CompanionFrame
        nav={{ active: true, push: jest.fn(), work: jest.fn(), more: jest.fn() }}
        state={state}
        name="Anne"
        code={code}
        busy={busy}
        bottom={100}
        messages={messages}
        posts={
          posts ??
          Array.from({ length: 329 }, (_, i) => ({
            id: String(i),
            slags: 'update',
            titel: 'Udgivelse',
            tekst: '',
            session_id: null,
            oprettet: '2026-12-27T18:00:00Z',
            foraeldet: i === 327,
            kan_afgoere: i === 328,
          }))
        }
        error={false}
        action={action}
        mode={mode}
        draft={(tekst) => setInsert(prev => ({ tekst, n: prev.n + 1 }))}
      >
        {showAnswer && last?.role === 'assistant' && (
          <CompanionReply id={String(last.id)}><Text>{last.content}</Text></CompanionReply>
        )}
      </CompanionFrame>
      <Composer
        indsaet={insert}
        working={false}
        onStop={jest.fn()}
        onSend={send}
        companion={{
          code: false,
          begin: state.begin,
          access: () => state.show('access'),
          status: 'ukendt',
          online: false,
        }}
      />
    </>
  )
}

it('keeps the mounted input and draft through first key, back and resume without sending', async () => {
  const v = await render(<Host />)
  expect(v.getByText('327 åbne notifikationer')).toBeTruthy()
  expect(v.queryByText(/nye beskeder/)).toBeNull()
  const input = v.getByPlaceholderText('Skriv til Jarvis')
  expect(v.getByTestId('greeting-hero')).toBeTruthy()
  await fireEvent.changeText(input, 'hej')
  expect(v.queryByTestId('greeting-hero')).toBeNull()
  await waitFor(() => expect(v.queryByTestId('home-setup', { includeHiddenElements: true })).toBeNull())
  expect(v.getByPlaceholderText('Skriv til Jarvis')).toBe(input)
  await fireEvent.press(v.getByLabelText(/Til start/))
  expect(v.getByTestId('greeting-hero')).toBeTruthy()
  await fireEvent.press(v.getByText('Fortsæt samtalen'))
  await waitFor(() => expect(v.getByDisplayValue('hej')).toBe(input))
  expect(send).not.toHaveBeenCalled()
  await fireEvent.press(v.getByText('Code'))
  expect(mode).toHaveBeenCalledWith(true)
})

it('opens the actual profile sheet and closes it without changing conversation', async () => {
  const v = await render(<Host />)
  await fireEvent.press(v.getByTestId('topbar-mere'))
  await fireEvent.press(v.getByRole('button', { name: /Startskærm/ }))
  expect(v.getByText('Hvordan skal jeg åbne?')).toBeTruthy()
  await fireEvent.press(v.getByLabelText('Luk'))
  expect(v.getByTestId('greeting-hero')).toBeTruthy()
})

it('åbner adgangene fra startsiden og viser hjælp efter et nej', async () => {
  const request = jest.requireMock('../lib/permissionRequests').bedOmTilladelse
  request.mockResolvedValueOnce(false)
  const v = await render(<Host />)
  await fireEvent.press(v.getByText('Adgange'))
  expect(v.getByText('Dine adgange')).toBeTruthy()
  await fireEvent.press(v.getByText('Kamera'))
  expect(request).not.toHaveBeenCalled()
  await fireEvent.press(v.getByText('Anmod om adgang'))
  expect(v.getByText('Det er helt okay')).toBeTruthy()
  await fireEvent.press(v.getByText('Hjælp mig med at ændre det'))
  expect(v.getByText('Vi tager det sammen')).toBeTruthy()
  await fireEvent.press(v.getByText('Alle adgange'))
  expect(v.getByText('Afvist · få hjælp')).toBeTruthy()
  expect(request).toHaveBeenCalledTimes(1)
  await fireEvent.press(v.getByLabelText('Luk'))
  await fireEvent.press(v.getByText('Adgange'))
  await fireEvent.press(v.getByText('Kamera'))
  expect(v.getByText('Vis mig hvordan')).toBeTruthy()
  expect(request).toHaveBeenCalledTimes(1)
})

it('bevarer flere indstillinger bag en særskilt indgang', async () => {
  const v = await render(<Host />)
  await fireEvent.press(v.getByTestId('topbar-mere'))
  expect(v.queryByText('Arbejdsområde')).toBeNull()
  await fireEvent.press(v.getByText('Samtaler'))
  expect(action).toHaveBeenCalledWith('menu')
})

it.each([false, true])('viser kun forslag i en tom, inaktiv samtale, code=%s', async (code) => {
  const v = await render(<Host code={code} />)
  await fireEvent.press(v.getByText('Fortsæt samtalen'))
  expect(v.getByText(code ? 'Gennemgå ændringer' : 'Dagens nyheder')).toBeTruthy()
  await v.rerender(<Host code={code} busy />)
  expect(v.queryByTestId('start-suggestions')).toBeNull()
  await v.rerender(<Host code={code} messages={[event()]} />)
  expect(v.queryByTestId('start-suggestions')).toBeNull()
})

it('keeps forecast, answer and shortcuts in one ordered cell and scopes them to the right turn', async () => {
  const choose = jest.fn()
  const chat = jest.fn()
  const ctx = { choose, chat, weather: latestWeather([event()], now), weatherId: 'a', answerId: 'a' }
  const cell = (id: string, busy = false, code = false) => (
    <ConversationContext.Provider value={{ ...ctx, busy, code }}>
      <CompanionReply id={id}>
        <Text>Tag handsker med</Text>
      </CompanionReply>
    </ConversationContext.Provider>
  )
  const v = await render(cell('a'))
  const row = v.getByTestId('companion-reply')
  expect(row.children).toHaveLength(3)
  expect(row.children[1]).toBe(v.getByText('Tag handsker med'))
  expect(v.getByText('Kl. 13')).toBeTruthy()
  expect(choose).not.toHaveBeenCalled()
  await fireEvent.press(v.getByText('Vælg by'))
  expect(choose).toHaveBeenCalledWith('weather')
  await v.rerender(cell('a', true))
  expect(v.queryByText('Vælg by')).toBeNull()
  expect(v.getByTestId('answer-weather')).toBeTruthy()
  await v.rerender(cell('previous'))
  expect(v.queryByTestId('companion-reply')).toBeNull()
  expect(v.getByText('Tag handsker med')).toBeTruthy()
  await v.rerender(cell('a', false, true))
  expect(v.queryByTestId('answer-weather')).toBeNull()
  await fireEvent.press(v.getByText('Til Chat'))
  expect(chat).toHaveBeenCalledTimes(1)
})

it('viser nyeste almindelige post, men åbner og kvitterer aldrig en post automatisk', async () => {
  const post = {
    id: 'one',
    titel: 'Nyt fra Rejseplanen',
    tekst: 'Svar om adgang til deres API',
    slags: 'mail',
    session_id: null,
    oprettet: '2026-12-27T18:00:00Z',
    foraeldet: false,
    kan_afgoere: false,
  }
  action.mockClear()
  const v = await render(
    <Host
      posts={[
        { ...post, id: 'old', titel: 'Gammel', oprettet: '2026-12-25T18:00:00Z' },
        { ...post, id: 'approval', titel: 'Venter', kan_afgoere: true },
        post,
        { ...post, id: 'stale', titel: 'Udløbet', foraeldet: true },
      ]}
    />,
  )
  await fireEvent.press(v.getByText('Nyt fra Rejseplanen'))
  expect(v.getAllByText('Svar om adgang til deres API')).toHaveLength(2)
  expect(action).not.toHaveBeenCalled()
  await fireEvent.press(v.getByText('Se al aktivitet'))
  expect(action).toHaveBeenCalledWith('activity')
})

it('tilbyder by uden GPS både før og efter et afslag, uden en ny forespørgsel', async () => {
  const request = jest.requireMock('../lib/permissionRequests').bedOmTilladelse
  request.mockClear().mockResolvedValueOnce(false)
  const v = await render(<Host messages={[event()]} />)
  const location = async () => {
    await fireEvent.press(v.getByText('Adgange'))
    await fireEvent.press(v.getByText('Placering'))
  }
  await location()
  await fireEvent.press(v.getByText('Brug Svendborg uden placering'))
  expect(v.getByLabelText('By').props.value).toBe('Svendborg')
  expect(request).not.toHaveBeenCalled()
  await fireEvent.press(v.getByLabelText('Luk'))
  await location()
  await fireEvent.press(v.getByText('Anmod om adgang'))
  await fireEvent.press(v.getByLabelText('Luk'))
  await location()
  expect(v.getByText('Vis mig hvordan')).toBeTruthy()
  expect(v.getByText('Brug Svendborg uden placering')).toBeTruthy()
  expect(request).toHaveBeenCalledTimes(1)
})

it('erstatter kun ét afsluttet rent vejrkald med kortet, aldrig arbejde eller fejl', () => {
  const turn = event()
  const blocks = JSON.parse(turn.content_json as string)
  const answer = { type: 'text', text: 'Det bliver tørt.' }
  const simple = (rows: unknown[]) =>
    latestWeather([{ ...turn, content_json: JSON.stringify(rows) }], now)?.simple
  expect(simple([...blocks, answer])).toBe(true)
  expect(simple([...blocks])).toBe(false)
  expect(simple([answer, ...blocks])).toBe(false)
  expect(simple([{ type: 'thinking', text: 'tanke' }, ...blocks, answer])).toBe(false)
  expect(simple([{ type: 'tool_use', name: 'bash', id: '2' }, ...blocks, answer])).toBe(false)
  expect(simple([{ ...blocks[0], status: 'running' }, blocks[1], answer])).not.toBe(true)
  expect(simple([blocks[0], { ...blocks[1], status: 'error' }, answer])).not.toBe(true)
})

it('viser kun et vejrråd med en frisk måling fra den valgte by', () => {
  const reading = latestWeather([event()], now)
  expect(weatherIntro(reading, now, 'Svendborg')).toContain('0,4° i Svendborg')
  expect(weatherIntro(reading, now, 'Odense')).toBeNull()
  expect(weatherIntro(reading, now + 900000, '')).toBeNull()
  expect(weatherIntro(null, now, '')).toBeNull()
})

it('beskriver den rigtige by og tid på døgnet i profilens startvalg', () => {
  expect(profileIntro('Svendborg', 7)).toBe('Din morgen i Svendborg')
  expect(profileIntro('Aarhus', 20)).toBe('Din aften i Aarhus')
  expect(profileIntro(undefined, 20)).toBe('Et overblik, før du skriver')
})

it('viser forbindelsen under skrivefeltet med detaljer, kø og adgangsknap', async () => {
  const handlers = { onSend: jest.fn(), onStop: jest.fn() }
  const base = { code: false, begin: jest.fn(), access: jest.fn(), status: 'vågen', online: true }
  const view = (connectivity: 'offline' | 'connected', outboxCount: number, reconnecting = false) =>
    <Composer {...handlers} companion={{ ...base, network: { connectivity, outboxCount, reconnecting } }} />
  const screen = await render(view('offline', 2))
  expect(screen.queryByText(/vågen/)).toBeNull()
  await fireEvent.press(screen.getByText('Jarvis · Offline · 2 i kø'))
  expect(screen.getByText('2 beskeder venter og sendes automatisk.')).toBeTruthy()
  await fireEvent.press(screen.getByLabelText('Luk'))
  await screen.rerender(view('connected', 1))
  expect(screen.getByText('Jarvis · 1 i kø')).toBeTruthy()
  expect(screen.queryByText(/genforbinder stream/i)).toBeNull()
  await screen.rerender(view('connected', 0, true))
  await fireEvent.press(screen.getByText('Jarvis · Genforbinder'))
  expect(screen.getByText('Genforbinder stream')).toBeTruthy()
  await screen.rerender(view('connected', 0))
  expect(screen.queryByText('Genforbinder stream')).toBeNull()
  expect(screen.getByText('Jarvis · vågen')).toBeTruthy()
  await fireEvent.press(screen.getByText('Adgange'))
  expect(base.access).toHaveBeenCalledTimes(1)
  expect(handlers.onSend).not.toHaveBeenCalled()
})

it('bevarer en ny Code-kladde når Chat kvitterer efter et skift', async () => {
  let finish!: () => void
  const send = jest.fn(() => new Promise<void>(resolve => { finish = resolve }))
  const view = (code: boolean) => <Composer sessionId={code ? 'code' : 'chat'} onSend={send}
    companion={{ code, begin: jest.fn(), access: jest.fn(), status: 'vågen', online: true }}
    onStop={jest.fn()} />
  const screen = await render(view(false))
  await fireEvent.changeText(screen.getByTestId('composer-input'), 'Hej')
  await fireEvent.press(screen.getByTestId('composer-button'))
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
  await screen.rerender(view(true))
  expect(screen.getByTestId('composer-input').props.value).toBe('')
  await fireEvent.changeText(screen.getByTestId('composer-input'), 'Kør lokalt')
  await act(async () => { finish() })
  expect(screen.getByTestId('composer-input').props.value).toBe('Kør lokalt')
})

it('åbner samtaler direkte og viser ingen prototypevalg', async () => {
  action.mockClear()
  const v = await render(<Host />)
  expect(v.queryByText(/Prøv første opstart|Sammenlign start/)).toBeNull()
  await fireEvent.press(v.getByLabelText('Menu'))
  expect(action).toHaveBeenCalledWith('menu')
  expect(v.queryByText('Hej, Anne')).toBeNull()
})

it('bevarer en kladde ved et aktivt valgt opfølgningsforslag uden at sende', async () => {
  send.mockClear()
  const messages: ChatMessage[] = [
    { ...event(), id: 'u', role: 'user', content_json: '[]', content: 'Hvad kan du?' },
    { ...event(), id: 'a', content_json: '[]', content: 'Her er nogle muligheder.' },
  ]
  const v = await render(<Host messages={messages} showAnswer />)
  await fireEvent.press(v.getByText('Fortsæt samtalen'))
  const input = v.getByTestId('composer-input')
  await fireEvent.changeText(input, 'På vej hjem.')
  await fireEvent.press(v.getByText('Min mail'))
  expect(input.props.value).toBe('På vej hjem.\nHvilke mails skal jeg være opmærksom på?')
  expect(send).not.toHaveBeenCalled()
})

it('holder forslagenes trykflade under Desk-vælgeren ved en tom Code-samtale', async () => {
  const screen = await render(<Host code />)
  await fireEvent.press(screen.getByText('Fortsæt samtalen'))
  const list = await screen.findByTestId('start-suggestions')
  expect(StyleSheet.flatten(list.props.style).top).toBeGreaterThanOrEqual(89)
  expect(list.props.keyboardShouldPersistTaps).toBe('always')
  await fireEvent.press(screen.getByText('Find relevante tests'))
  expect(await screen.findByDisplayValue('Hvilke tests dækker ændringerne i dette arbejdsområde?')).toBeTruthy()
})

it('åbner og lukker profilen mens Android stadig henter indstillinger for bevægelse', async () => {
  const preference = jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled')
    .mockImplementation(() => new Promise<boolean>(() => {}))
  try {
    const view = await render(<Host />)
    await fireEvent.press(view.getByTestId('topbar-mere'))
    expect(await view.findByText('Startskærm')).toBeTruthy()
    await fireEvent.press(view.getByLabelText('Luk'))
    expect(view.queryByText('Startskærm')).toBeNull()
    await view.unmount()
  } finally {
    preference.mockRestore()
  }
})

it('bevarer vejrværktøjer med Unicode-escapes efter store, uvedkommende svar', () => {
  const reading = event()
  reading.content_json = String(reading.content_json).replace('get_weather', 'get_\\u0077eather')
  const other = { ...event(), content_json: JSON.stringify([{ type: 'text', text: 'a'.repeat(50000) }]) }
  expect(latestWeather([reading, other], now)?.city).toBe('Svendborg')
})
