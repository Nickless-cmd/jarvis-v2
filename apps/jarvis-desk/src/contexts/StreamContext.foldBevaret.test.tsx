// Acceptkrav 31 (Intelligent UI vNext): «hung/reconnecting retains fold».
// Under hung → reconnecting → genoptag maa den allerede foldede tur beholde
// `blocks`, `svarLaast` og `finalAnswerStarted` uaendret.
import { describe, it, expect, vi } from 'vitest'
import type { ReactNode } from 'react'
import { renderHook, act } from '@testing-library/react'
import { StreamProvider } from './StreamContext'
import { useStream } from '../hooks/useStream'

interface H {
  onEvent: (e: unknown) => void
  onRunId: (id: string) => void
  onHung: () => void
  onReconnecting: (n: number) => void
  onInterrupted: () => void
  onError: (e: Error) => void
  onComplete: () => void
}
const ref: { current: H | null } = { current: null }
vi.mock('../lib/streamClient', () => ({
  startStream: (_r: unknown, h: H) => { ref.current = h; return { abort: vi.fn(), getRunId: () => 'visible-1' } },
  StreamError: class extends Error { category = 'unknown'; retryable = false },
}))
const followRunMock = vi.fn((..._a: unknown[]) => ({ abort: vi.fn() }))
vi.mock('../lib/api', () => ({
  cancelRun: vi.fn().mockResolvedValue(undefined),
  approveTool: vi.fn(), denyTool: vi.fn(),
  followRun: (...a: unknown[]) => followRunMock(...a),
  hentVentendeGodkendelse: vi.fn(async () => null),
  hentVentendeGodkendelseOveralt: vi.fn(async () => null),
}))
const cfg = { apiBaseUrl: 'http://t', authToken: 't' }
const wrapper = ({ children }: { children: ReactNode }) => <StreamProvider config={cfg}>{children}</StreamProvider>
const ramme = () => act(() => new Promise<void>((r) => setTimeout(r, 150)))

describe('StreamContext — hung/reconnecting bevarer foldet svar (acceptkrav 31)', () => {
  it('blocks, svarLaast og finalAnswerStarted er uaendrede efter onHung → onReconnecting → genoptag', async () => {
    const { result, unmount } = renderHook(() => useStream(), { wrapper })
    act(() => { result.current.send('hej', { sessionId: 's' }) })
    act(() => {
      ref.current!.onRunId('visible-1')
      ref.current!.onEvent({ type: 'message_start', message: { id: 'visible-1', model: 'm', provider: 'p', lane: 'l', session_id: 's', usage: { input_tokens: 0, output_tokens: 0 } } })
      ref.current!.onEvent({ type: 'system_event', kind: 'final_answer_start', payload: { run_id: 'visible-1' } })
      ref.current!.onEvent({ type: 'content_block_start', index: 0, content_block: { type: 'text', text: '', phase: 'final_answer' } })
      ref.current!.onEvent({ type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'Det foldede svar' } })
    })
    await ramme()
    const foer = {
      blocks: result.current.blocks,
      svarLaast: result.current.svarLaast,
      finalAnswerStarted: result.current.finalAnswerStarted,
    }
    // Forudsaetning: der ER noget at miste.
    expect(foer.finalAnswerStarted).toBe(true)
    expect(foer.svarLaast).toBe(true)
    expect(foer.blocks.length).toBeGreaterThan(0)

    act(() => { ref.current!.onHung() })
    await ramme()
    expect(result.current.status).toBe('hung')
    expect(result.current.blocks).toEqual(foer.blocks)
    expect(result.current.svarLaast).toBe(true)
    expect(result.current.finalAnswerStarted).toBe(true)

    act(() => { ref.current!.onReconnecting(1) })
    await ramme()
    expect(result.current.status).toBe('reconnecting')
    expect(result.current.blocks).toEqual(foer.blocks)
    expect(result.current.svarLaast).toBe(true)
    expect(result.current.finalAnswerStarted).toBe(true)

    // Genoptag: followRun leverer en replay af SAMME blok — identitet og tekst bevares.
    act(() => { ref.current!.onError(Object.assign(new Error('net'), { category: 'network', retryable: true }) as unknown as Error) })
    await act(() => new Promise<void>((r) => setTimeout(r, 1100)))
    expect(followRunMock).toHaveBeenCalled()
    const onEvent = followRunMock.mock.calls.at(-1)![2] as (e: unknown) => void
    act(() => {
      onEvent({ type: 'content_block_start', index: 0, content_block: { type: 'text', text: '', phase: 'final_answer' } })
      onEvent({ type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'Det foldede svar' } })
    })
    await ramme()
    expect(result.current.svarLaast).toBe(true)
    expect(result.current.finalAnswerStarted).toBe(true)
    expect(result.current.blocks.length).toBe(foer.blocks.length)
    expect((result.current.blocks[0] as { blokId?: string }).blokId).toBe((foer.blocks[0] as { blokId?: string }).blokId)
    unmount()
  })
})
