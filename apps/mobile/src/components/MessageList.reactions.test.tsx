import { act, fireEvent, render, waitFor } from '@testing-library/react-native'
import { MessageList } from './MessageList'
import type { ChatMessage } from '../lib/types'

jest.mock('../state/AuthContext', () => {
  const config = { apiBaseUrl: 'https://api.srvlab.dk/', authToken: 'token' }
  return {
    ...jest.requireActual('../state/AuthContext'),
    useAuth: () => ({ config }),
    useAuthOptional: () => ({ config }),
  }
})

const messages: ChatMessage[] = [
  { id: 'u-srv', role: 'user', content: 'tak', created_at: '2026-12-10T10:00:00Z' },
  { id: 'a1', role: 'assistant', content: 'Første afsnit.\n\nAndet afsnit.', created_at: '2026-12-10T10:00:01Z', content_json: [
    { type: 'text', text: 'Første afsnit.' },
    { type: 'tool_use', id: 't1', name: 'bash', input: {} },
    { type: 'tool_result', tool_use_id: 't1', content: 'ok' },
    { type: 'text', text: 'Andet afsnit.' },
  ] },
]

let posts: { url: string; body: Record<string, unknown> }[]
let enabled: boolean
let postStatus: number

beforeEach(() => {
  posts = []; enabled = true; postStatus = 200
  global.fetch = jest.fn(async (url: string, init?: RequestInit) => {
    let json: unknown = {}
    let status = 200
    if (init?.method === 'POST') {
      posts.push({ url, body: JSON.parse(String(init.body)) })
      status = postStatus
      json = { status: 'ok', reaction: '👍', revision: 4 }
    } else if (url.endsWith('/reaction-state')) json = { reactions: {}, revisions: { a1: 3 } }
    else if (url.endsWith('/assistant-reactions')) json = { reactions: { 'u-srv': '🙏' } }
    else if (url.endsWith('/preferences')) json = { message_reactions_enabled: enabled }
    return { ok: status < 300, status, json: async () => json, headers: { get: () => null } }
  }) as never
})

const view = () => render(<MessageList messages={messages} blocks={[]} sessionId="s1" />)

it('viser Jarvis\' reaktion på brugerens besked', async () => {
  const screen = await view()
  await waitFor(() => expect(screen.getByLabelText('Jarvis reagerede 🙏')).toBeTruthy())
})

it('reagerer på turens server-id med kendt revision, én gang pr. delt svar', async () => {
  const screen = await view()
  await waitFor(() => expect(screen.getByTestId('msg-body')).toBeTruthy())
  await act(async () => { fireEvent.press(screen.getByTestId('msg-body')) })   // handlinger er skjult til man trykker
  await waitFor(() => expect(screen.getAllByTestId('msg-reaction-open')).toHaveLength(1))
  await act(async () => { fireEvent.press(screen.getByTestId('msg-reaction-open')) })
  await act(async () => { fireEvent.press(screen.getByTestId('msg-reaction-👍')) })
  expect(posts).toEqual([{
    url: 'https://api.srvlab.dk/chat/messages/a1/reaction',
    body: { reaction: '👍', session_id: 's1', expected_revision: 3 },
  }])
})

it('ruller tilbage når serveren afviser en forældet revision', async () => {
  postStatus = 409
  const screen = await view()
  await waitFor(() => expect(screen.getByTestId('msg-body')).toBeTruthy())
  await act(async () => { fireEvent.press(screen.getByTestId('msg-body')) })
  await waitFor(() => expect(screen.getByTestId('msg-reaction-open')).toBeTruthy())
  await act(async () => { fireEvent.press(screen.getByTestId('msg-reaction-open')) })
  await act(async () => { fireEvent.press(screen.getByTestId('msg-reaction-👍')) })
  expect(posts).toHaveLength(1)
  expect(screen.queryByLabelText('Din reaktion 👍')).toBeNull()
})

it('skjuler begge retninger når reaktioner er slået fra', async () => {
  enabled = false
  const screen = await view()
  await act(async () => {})
  expect(screen.queryByLabelText('Jarvis reagerede 🙏')).toBeNull()
  expect(screen.queryByTestId('msg-reaction-open')).toBeNull()
})
