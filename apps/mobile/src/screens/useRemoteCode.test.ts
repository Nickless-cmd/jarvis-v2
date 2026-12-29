import { act, renderHook } from '@testing-library/react-native'
import { Alert } from 'react-native'
import { useRemoteCode } from './useRemoteCode'
import { useSessionOpener } from './useSessionOpener'
import type { useSessions } from '../state/SessionContext'

jest.mock('../lib/apiClient', () => ({
  hentKodeAdgang: jest.fn(async () => ({ kraevAktivt: true, kodeTilladt: false })),
}))
jest.mock('../lib/lastSeen', () => ({ markSeen: jest.fn() }))

const config = { apiBaseUrl: 'https://test.invalid/', authToken: 'test' }
const desk = { id: 'desk', kind: 'code', title: 'Desk', updated_at: '' }
const sessionMocks = () => ({
  activeId: null,
  sessions: [],
  loading: false,
  sessionLoadError: '',
  refresh: jest.fn().mockResolvedValue([desk]),
  select: jest.fn().mockResolvedValue(desk),
} as unknown as ReturnType<typeof useSessions>)

afterEach(() => { jest.restoreAllMocks(); jest.useRealTimers() })

it('opens a newly shared Desk session, keeps a revoked session closed and pauses in background', async () => {
  jest.useFakeTimers()
  const sessions = sessionMocks()
  const { rerender } = await renderHook(({ foreground }: { foreground: boolean }) =>
    useRemoteCode(config, true, foreground, sessions, false), { initialProps: { foreground: true } })
  await act(async () => { jest.advanceTimersByTime(8000) })
  expect(sessions.refresh).toHaveBeenCalledWith(config, 'code', true)
  expect(sessions.select).toHaveBeenCalledWith(config, 'desk')
  sessions.activeId = 'desk'
  await act(async () => { jest.advanceTimersByTime(8000) })
  expect(sessions.select).toHaveBeenCalledWith(config, 'desk', true)
  sessions.activeId = null
  sessions.sessionLoadError = 'Ikke længere delt'
  await act(async () => { jest.advanceTimersByTime(8000) })
  expect(sessions.select).toHaveBeenCalledTimes(2)
  await rerender({ foreground: false })
  await act(async () => { jest.advanceTimersByTime(8000) })
  expect(sessions.refresh).toHaveBeenCalledTimes(3)
})

it('routes links by server kind and never consumes attachments or marks rejected links as read', async () => {
  const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined)
  const sessions = sessionMocks()
  sessions.activeId = 'chat'
  const options = { config, sessions, changing: false, code: false,
    onSkiftFlade: jest.fn(), begin: jest.fn(), setPanelOpen: jest.fn(), setLastSeen: jest.fn() }
  const { result, rerender } = await renderHook(({ hasAttachments }: { hasAttachments: boolean }) =>
    useSessionOpener({ ...options, hasAttachments }), { initialProps: { hasAttachments: true } })
  expect(await result.current.handleSelectSession('desk')).toBe(false)
  expect(sessions.select).not.toHaveBeenCalled()
  expect(alert).toHaveBeenCalledWith('Send eller fjern vedhæftningerne først')
  await rerender({ hasAttachments: false })
  ;(sessions.select as jest.Mock).mockRejectedValueOnce({ statusCode: 404 })
  expect(await result.current.handleSelectSession('desk')).toBe(false)
  expect(alert).toHaveBeenCalledWith('Kunne ikke åbne samtalen', expect.stringContaining('Remote Control'))
  expect(options.setLastSeen).not.toHaveBeenCalled()
  expect(await result.current.handleSelectSession('desk')).toBe(true)
  expect(options.onSkiftFlade).toHaveBeenCalledWith(true)
  expect(options.setLastSeen).toHaveBeenCalledTimes(1)
})
