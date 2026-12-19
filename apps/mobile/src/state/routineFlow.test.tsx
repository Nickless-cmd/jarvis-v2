jest.mock('expo-secure-store', () => { const data = new Map<string, string>(); return { getItemAsync: async (key: string) => data.get(key) ?? null, setItemAsync: async (key: string, value: string) => { data.set(key, value) } } })
import { act, render, waitFor } from '@testing-library/react-native'
import { Text } from 'react-native'
import { SessionProvider, useSessions } from './SessionContext'

const base = 'https://routine-flow.test'
function Probe() {
  const { select, messages, sessionLoadError } = useSessions()
  return <>
    <Text onPress={() => select({ apiBaseUrl: base, authToken: 'a' }, 'routine-a').catch(() => undefined)}>A</Text>
    <Text onPress={() => select({ apiBaseUrl: base, authToken: 'b' }, 'routine-b').catch(() => undefined)}>B</Text>
    <Text>{messages.map((m) => m.content).join(',') || 'empty'}</Text>
    <Text>{sessionLoadError}</Text>
  </>
}

afterEach(() => jest.restoreAllMocks())

it('pins a real negotiated response and refuses a later legacy downgrade after remount', async () => {
  let mode = 'scoped'
  global.fetch = jest.fn(async (_url, init) => {
    expect((init?.headers as Record<string, string>).Authorization).toBe('Bearer a')
    return { ok: true, status: 200, json: async () => mode === 'scoped'
      ? { mode, messages: [{ id: 'm', role: 'assistant', content: 'safe', created_at: 'now' }] }
      : { mode: 'legacy', messages: [] } }
  }) as jest.Mock
  const first = await render(<SessionProvider><Probe /></SessionProvider>)
  await act(async () => { await first.getByText('A').props.onPress() })
  expect(first.getByText('safe')).toBeTruthy()
  await first.unmount()
  mode = 'legacy'
  const second = await render(<SessionProvider><Probe /></SessionProvider>)
  await act(async () => { await second.getByText('A').props.onPress() })
  expect(second.queryByText('safe')).toBeNull()
  expect(second.getByText('Rutinesamtalen kan ikke indlæses sikkert. Opdater serveren, eller prøv igen senere.')).toBeTruthy()
  expect(global.fetch).toHaveBeenCalledTimes(2)
})

it('never renders a delayed previous account response over the current account', async () => {
  let finish!: (value: unknown) => void
  global.fetch = jest.fn((_url, init) => {
    const auth = (init?.headers as Record<string, string>).Authorization
    if (auth === 'Bearer a') return new Promise((resolve) => { finish = resolve })
    return Promise.resolve({ ok: true, status: 200, json: async () => ({ mode: 'scoped', messages: [{ id: 'b', role: 'assistant', content: 'only-b', created_at: 'now' }] }) })
  }) as jest.Mock
  const screen = await render(<SessionProvider><Probe /></SessionProvider>)
  await act(async () => { screen.getByText('A').props.onPress() })
  await act(async () => { screen.getByText('B').props.onPress() })
  await waitFor(() => expect(screen.getByText('only-b')).toBeTruthy())
  await act(async () => { finish({ ok: true, status: 200, json: async () => ({ mode: 'scoped', messages: [{ id: 'a', role: 'assistant', content: 'private-a', created_at: 'now' }] }) }) })
  expect(screen.queryByText('private-a')).toBeNull()
})
