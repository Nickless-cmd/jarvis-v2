import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useBeskedReaktioner } from './useBeskedReaktioner'
import { hentJarvisReactions, hentSessionReactions, sendMessageReaction } from '../lib/feedbackApi'
vi.mock('../lib/feedbackApi', () => ({
  hentJarvisReactions: vi.fn(), hentSessionReactions: vi.fn(), sendMessageReaction: vi.fn(),
}))
const config = { apiBaseUrl: 'https://example.test', authToken: 'test' }
beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(hentSessionReactions).mockResolvedValue({})
  vi.mocked(hentJarvisReactions).mockResolvedValue({})
})
describe('reaction session boundaries', () => {
  it('does not let an old session response overwrite a new session mutation', async () => {
    const completions: Array<(v: { status: string; reaction: string }) => void> = []
    vi.mocked(sendMessageReaction).mockImplementation(() => new Promise(resolve => completions.push(resolve)))
    const { result, rerender } = renderHook(({ sid }) => useBeskedReaktioner(config, sid), { initialProps: { sid: 'a' } })
    await act(async () => {})
    let old!: Promise<boolean>
    act(() => { old = result.current.setReaction('same', '😄') })
    rerender({ sid: 'b' })
    await act(async () => {})
    let current!: Promise<boolean>
    act(() => { current = result.current.setReaction('same', '🤔') })
    await act(async () => { completions[0]!({ status: 'ok', reaction: '😄' }); await old })
    expect(result.current.reactions).toEqual({ same: '🤔' })
    await act(async () => { completions[1]!({ status: 'ok', reaction: '🤔' }); await current })
    expect(result.current.reactions).toEqual({ same: '🤔' })
  })
  it('refreshes assistant expressions at turn completion and keeps them separate', async () => {
    vi.mocked(hentJarvisReactions).mockResolvedValueOnce({}).mockResolvedValueOnce({ user: '😄' })
    const { result, rerender } = renderHook(({ working }) => useBeskedReaktioner(config, 'a', working), { initialProps: { working: true } })
    await act(async () => {})
    rerender({ working: false })
    await waitFor(() => expect(result.current.assistantReactions).toEqual({ user: '😄' }))
    expect(result.current.reactions).toEqual({})
  })
})
