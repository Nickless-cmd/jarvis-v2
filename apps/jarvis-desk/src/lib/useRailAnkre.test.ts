import { act, renderHook } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { getSessionMilestones } from './api'
import { useRailAnkre } from './useRailAnkre'

vi.mock('./api', () => ({ getSessionMilestones: vi.fn() }))
const hent = vi.mocked(getSessionMilestones)
const messages = Array.from({ length: 10 }, (_, n) => ({ id: String(n), role: 'user', content: [] }))
const start = { session: 'a', token: 't', idle: true, rows: messages }
const useTestRail = ({ session, token, idle, rows }: typeof start) =>
  useRailAnkre({ apiBaseUrl: '/local', authToken: token }, session, rows, idle)

function udsat() {
  let done!: (value: Awaited<ReturnType<typeof hent>>) => void
  hent.mockImplementationOnce(() => new Promise(resolve => { done = resolve }))
  return async (label?: string) => act(async () => done({
    milestones: label ? [{ anchor_id: '0', title: label }] : [],
  }))
}

beforeEach(() => { hent.mockReset().mockResolvedValue({ milestones: [] }) })

it('bruger lokale ankre i korte samtaler og henter kun én gang ved åbning', async () => {
  const svar = udsat()
  const { result, rerender } = renderHook(useTestRail, { initialProps: { ...start, rows: messages.slice(0, 3) } })
  expect(result.current).toHaveLength(3)
  expect(hent).not.toHaveBeenCalled()
  rerender(start)
  rerender({ ...start, idle: false })
  await svar('Første')
  expect(hent).toHaveBeenCalledTimes(1)
  expect(result.current[0]?.label).toBe('Første')
})

it('lader seneste afsluttede tur vinde, også ved et gyldigt tomt svar', async () => {
  const a = udsat(), b = udsat(), c = udsat()
  const { result, rerender } = renderHook(useTestRail, { initialProps: start })
  expect(hent).toHaveBeenCalledTimes(1)
  rerender({ ...start, idle: false })
  rerender(start)
  await b('Nyt')
  await a('Forældet')
  expect(result.current[0]?.label).toBe('Nyt')
  rerender({ ...start, idle: false })
  rerender(start)
  expect(result.current[0]?.label).toBe('Nyt')
  await c()
  expect(result.current).toEqual([])
})

it('isolerer sene svar på tværs af samtale og login med samme besked-id', async () => {
  const a = udsat(), b = udsat(), c = udsat()
  const { result, rerender } = renderHook(useTestRail, { initialProps: start })
  rerender({ ...start, session: 'b' })
  await b('Anden')
  await a('Første')
  expect(result.current[0]?.label).toBe('Anden')
  rerender({ ...start, session: 'b', token: 'ny' })
  expect(result.current).toEqual([])
  await c('Ny')
  expect(result.current[0]?.label).toBe('Ny')
})

it('lader Code overtage et dybt link og henter også ved manglende sessionsliste', async () => {
  vi.useFakeTimers()
  try {
    const svar = udsat()
    const { result, rerender } = renderHook(({ sid, venter }: { sid: string | null; venter: boolean }) =>
      useRailAnkre({ apiBaseUrl: '/local', authToken: 't' }, sid, messages, true, [], venter),
      { initialProps: { sid: 'a' as string | null, venter: true } })
    act(() => { vi.advanceTimersByTime(180) })
    rerender({ sid: null, venter: false })
    act(() => { vi.advanceTimersByTime(500) })
    expect(hent).not.toHaveBeenCalled()
    rerender({ sid: 'b', venter: true })
    act(() => { vi.advanceTimersByTime(250) })
    rerender({ sid: 'b', venter: false })
    await svar('Anden')
    expect(hent).toHaveBeenCalledTimes(1)
    expect(result.current[0]?.label).toBe('Anden')
  } finally { vi.useRealTimers() }
})
