import { fireEvent, render, waitFor } from '@testing-library/react-native'
import { Composer } from '../components/Composer'
import { CompanionFrame, useCompanion } from './Companion'
import { latestWeather } from './weather'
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
function Host() {
  const state = useCompanion(null, true)
  return (
    <>
      <CompanionFrame
        nav={{ active: true, push: jest.fn(), work: jest.fn(), more: jest.fn() }}
        state={state}
        name="Anne"
        code={false}
        busy={false}
        bottom={100}
        messages={[]}
        posts={Array.from({ length: 329 }, (_, i) => ({
          id: String(i), slags: 'update', titel: 'Udgivelse', tekst: '', session_id: null,
          oprettet: '2026-12-27T18:00:00Z', foraeldet: i === 327, kan_afgoere: i === 328,
        }))}
        error={false}
        action={action}
        mode={mode}
        draft={jest.fn()}
      >
        {null}
      </CompanionFrame>
      <Composer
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
  await fireEvent.press(v.getByText('Sammenlign start'))
  expect(v.getByText('Hvordan skal jeg åbne?')).toBeTruthy()
  await fireEvent.press(v.getByLabelText('Luk'))
  expect(v.getByTestId('greeting-hero')).toBeTruthy()
})
