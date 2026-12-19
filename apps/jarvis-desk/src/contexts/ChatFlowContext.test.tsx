import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ReactNode } from 'react'
import { ChatFlowProvider } from './ChatFlowContext'
import { useChatFlow } from '../hooks/useChatFlow'
import type { ChatFlowState } from '../lib/chatFlowApi'

const getState = vi.fn()
const patchState = vi.fn()

vi.mock('../lib/chatFlowApi', async () => {
  const actual = await vi.importActual<typeof import('../lib/chatFlowApi')>('../lib/chatFlowApi')
  return {
    ...actual,
    getChatFlowState: (...args: unknown[]) => getState(...args),
    patchChatFlowState: (...args: unknown[]) => patchState(...args),
  }
})

const living: ChatFlowState = {
  preference: 'living', onboarding_seen: false, explicit_user_choice: false,
  suggestions_enabled: true, last_suggestion_kind: null, last_suggestion_at: null,
  message_reactions_enabled: true, reaction_learning_enabled: false,
  suggestion_rejections: 0, short_direct_runs: 0, multi_step_runs: 0,
  work_expansions: 0, living_overrides: 0, calm_overrides: 0,
  updated_at: '2026-10-15T10:00:00Z',
}
const calm: ChatFlowState = { ...living, message_reactions_enabled: false, updated_at: '2026-10-15T11:00:00Z' }
const config = { apiBaseUrl: 'https://jarvis.test', authToken: 'token' }

function Probe() {
  const flow = useChatFlow()
  return <><span data-testid="reactions">{String(flow.state.message_reactions_enabled)}</span><button onClick={() => void flow.setMessageReactionsEnabled(false)}>slå reaktioner fra</button></>
}

function provider(userId: string, children: ReactNode = <Probe />) {
  return <ChatFlowProvider config={config} identity={{ user_id: userId, display_name: userId, role: 'member' }}>{children}</ChatFlowProvider>
}

describe('ChatFlowProvider', () => {
  beforeEach(() => {
    localStorage.clear()
    getState.mockReset().mockResolvedValue(living)
    patchState.mockReset().mockResolvedValue(calm)
  })
  afterEach(() => vi.restoreAllMocks())

  it('hydrates from the authenticated server state', async () => {
    getState.mockResolvedValue(calm)
    render(provider('user-a'))
    await waitFor(() => expect(screen.getByTestId('reactions')).toHaveTextContent('false'))
  })

  it('does not apply a late response from the previous account', async () => {
    let resolveFirst!: (state: ChatFlowState) => void
    const first = new Promise<ChatFlowState>((resolve) => { resolveFirst = resolve })
    getState.mockReturnValueOnce(first).mockResolvedValueOnce(calm)
    const view = render(provider('user-a'))
    view.rerender(provider('user-b'))
    resolveFirst(living)
    await waitFor(() => expect(screen.getByTestId('reactions')).toHaveTextContent('false'))
    expect(localStorage.getItem('jarvis-desk:chat-flow:user-a')).toBeNull()
  })

  it('namespaces cached state by authenticated user', async () => {
    getState.mockResolvedValue(calm)
    render(provider('user-a'))
    await waitFor(() => expect(localStorage.getItem('jarvis-desk:chat-flow:user-a')).toContain('"message_reactions_enabled":false'))
    expect(localStorage.getItem('jarvis-desk:chat-flow:user-b')).toBeNull()
  })

  it('keeps the last confirmed state when persistence fails', async () => {
    patchState.mockRejectedValue(new Error('offline'))
    render(provider('user-a'))
    await waitFor(() => expect(getState).toHaveBeenCalled())
    screen.getByRole('button', { name: 'slå reaktioner fra' }).click()
    await waitFor(() => expect(patchState).toHaveBeenCalled())
    expect(screen.getByTestId('reactions')).toHaveTextContent('true')
  })
})
