import 'fake-indexeddb/auto'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import type { ReactNode } from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { SettingsProvider } from './SettingsContext'
import { useSettings } from '../hooks/useSettings'
import { writeBrowserConfig, readBrowserConfig } from '../lib/browserConfig'
import { reportUnauthorized } from '../lib/authEvents'
import { whoami } from '../lib/api'
import { StreamError } from '../lib/streamClient'
import { draftKeyFor } from '../lib/composerPrefs'
import { getLocalPasteStore } from '../lib/pasteScope'
import { registerLiveSubscription, activeLiveSubscriptionCount, stopAllLiveSubscriptions } from '../lib/liveSubscriptions'

vi.mock('../lib/api', () => ({
  whoami: vi.fn().mockResolvedValue({ user_id: 'u1', display_name: 'Bjørn', role: 'owner' }),
}))

describe('SettingsContext', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.mocked(whoami).mockResolvedValue({ user_id: 'u1', display_name: 'Bjørn', role: 'owner' })
  })

  it('loads browser login and validates it before reporting ready', async () => {
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'test-token' })
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.auth?.role).toBe('owner'))
    expect(result.current.settings?.apiBaseUrl).toBe(apiBaseUrl)
    expect(result.current.settings?.authToken).toBe('test-token')
  })

  it('logout (authToken -> null) aborterer alle live-abonnementer; token-fornyelse gør ikke', async () => {
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'test-token' })
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.authStatus).toBe('ready'))
    stopAllLiveSubscriptions()
    const abort = vi.fn()
    registerLiveSubscription(abort)
    await act(async () => { await result.current.update({ authToken: 'renewed-token' }) })
    expect(abort).not.toHaveBeenCalled()
    await act(async () => { await result.current.update({ authToken: null }) })
    expect(abort).toHaveBeenCalledTimes(1)
    expect(activeLiveSubscriptionCount()).toBe(0)
  })

  it('server-skift, bruger-skift og 401 aborterer alle live-abonnementer (acceptrække 49)', async () => {
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'u1-token' }) // noqa: literal-credential
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.auth?.user_id).toBe('u1'))
    stopAllLiveSubscriptions()

    // 1) Bruger-skift (ny user_id fra whoami) skal stoppe aktive live-abonnementer
    const abortUserSwitch = vi.fn()
    registerLiveSubscription(abortUserSwitch)
    vi.mocked(whoami).mockResolvedValueOnce({ user_id: 'u2', display_name: 'Mikkel', role: 'member' })
    await act(async () => { await result.current.update({ authToken: 'u2-token' }) }) // noqa: literal-credential
    await waitFor(() => expect(result.current.auth?.user_id).toBe('u2'))
    expect(abortUserSwitch).toHaveBeenCalledTimes(1)
    expect(activeLiveSubscriptionCount()).toBe(0)

    // 2) Server-skift skal straks stoppe aktive live-abonnementer
    const abortServerSwitch = vi.fn()
    registerLiveSubscription(abortServerSwitch)
    await act(async () => { await result.current.update({ apiBaseUrl: 'https://server-b.test/' }) })
    expect(abortServerSwitch).toHaveBeenCalledTimes(1)
    expect(activeLiveSubscriptionCount()).toBe(0)

    // 3) 401 unauthorized event skal stoppe aktive live-abonnementer
    const abort401 = vi.fn()
    registerLiveSubscription(abort401)
    act(() => reportUnauthorized())
    await waitFor(() => expect(result.current.isConfigured).toBe(false))
    expect(abort401).toHaveBeenCalledTimes(1)
    expect(activeLiveSubscriptionCount()).toBe(0)
  })

  it('401 fra whoami nulstiller sporet bruger også i ikke-browser-tilstand (Electron)', async () => {
    const wrapper = ({ children }: { children: ReactNode }) => (
      <SettingsProvider initialConfig={{ apiBaseUrl: 'https://srv.test/', authToken: 'u1-token' }}>{children}</SettingsProvider> // noqa: literal-credential
    )
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.auth?.user_id).toBe('u1'))
    stopAllLiveSubscriptions()

    // whoami afvises med 401 -> ref skal nulstilles selvom browser === false
    const callsBefore = vi.mocked(whoami).mock.calls.length
    vi.mocked(whoami).mockRejectedValueOnce(new StreamError('auth', 'HTTP 401', { statusCode: 401 }))
    await act(async () => { await result.current.update({ authToken: 'expired-token' }) }) // noqa: literal-credential
    await waitFor(() => expect(vi.mocked(whoami).mock.calls.length).toBe(callsBefore + 1))
    await act(async () => { await Promise.resolve() })

    // Nyt login som anden bruger maa IKKE tolkes som bruger-skift fra gammelt id
    const abort = vi.fn()
    registerLiveSubscription(abort)
    vi.mocked(whoami).mockResolvedValueOnce({ user_id: 'u2', display_name: 'Mikkel', role: 'member' })
    await act(async () => { await result.current.update({ authToken: 'u2-token' }) }) // noqa: literal-credential
    await waitFor(() => expect(result.current.auth?.user_id).toBe('u2'))
    expect(abort).not.toHaveBeenCalled()
    stopAllLiveSubscriptions()
  })

  it('bliver ikke hængende i «checking» når fornyelsen giver samme token', async () => {
    // MÅLT 9/11-2026: `fornyOmNoedvendigt` kalder `update` med det token
    // serveren svarede. Er svaret det SAMME token, satte `update` alligevel
    // `checking` — men whoami-effekten fyrer kun når `authToken` ÆNDRER sig,
    // så «Kontrollerer login…» blev aldrig afløst. Fladen stod fast.
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'test-token' })
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.authStatus).toBe('ready'))
    await act(async () => { await result.current.update({ authToken: 'test-token' }) })
    expect(result.current.authStatus).toBe('ready')
    expect(result.current.auth?.role).toBe('owner')
  })

  it('tjekker login igen når tokenet faktisk skifter', async () => {
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'test-token' })
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.authStatus).toBe('ready'))
    const foer = vi.mocked(whoami).mock.calls.length
    await act(async () => { await result.current.update({ authToken: 'andet-token' }) })
    expect(readBrowserConfig().authToken).toBe('andet-token')
    await waitFor(() => expect(vi.mocked(whoami).mock.calls.length).toBeGreaterThan(foer))
    await waitFor(() => expect(result.current.authStatus).toBe('ready'))
  })

  it('rydder gamle private PWA-kladden ved medlemslogin', async () => {
    localStorage.setItem(draftKeyFor('chat'), JSON.stringify('gammel privat tekst'))
    localStorage.setItem('jarvis-desk:composerHistory', JSON.stringify(['tidligere besked']))
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'test-token' })
    vi.mocked(whoami).mockResolvedValue({ user_id: 'member', display_name: 'Medlem', role: 'member' })
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.auth?.role).toBe('member'))
    expect(localStorage.getItem(draftKeyFor('chat'))).toBeNull()
    expect(localStorage.getItem('jarvis-desk:composerHistory')).toBeNull()
  })

  it('clears browser login after an unauthorized API request', async () => {
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'test-token' })
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.auth?.role).toBe('owner'))
    act(() => reportUnauthorized())
    await waitFor(() => expect(result.current.isConfigured).toBe(false))
    expect(readBrowserConfig().authToken).toBeNull()
  })

  it('keeps browser login when whoami is unreachable', async () => {
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'test-token' })
    vi.mocked(whoami).mockRejectedValue(new StreamError('network', 'offline'))
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.authStatus).toBe('offline'))
    expect(readBrowserConfig().authToken).toBe('test-token')
  })

  it('clears a rejected browser login but keeps a forbidden one', async () => {
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'test-token' })
    vi.mocked(whoami).mockRejectedValue(new StreamError('auth', 'HTTP 401', { statusCode: 401 }))
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const first = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(first.result.current.isConfigured).toBe(false))
    expect(readBrowserConfig().authToken).toBeNull()
    first.unmount()
    writeBrowserConfig({ apiBaseUrl, authToken: 'test-token' })
    vi.mocked(whoami).mockRejectedValue(new StreamError('auth', 'HTTP 403', { statusCode: 403 }))
    const second = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(second.result.current.authStatus).toBe('offline'))
    expect(readBrowserConfig().authToken).toBe('test-token')
  })

  it('isConfigured=false when no apiBaseUrl/token', () => {
    const wrapper = ({ children }: { children: ReactNode }) => (
      <SettingsProvider initialConfig={{ apiBaseUrl: '', authToken: null }}>{children}</SettingsProvider>
    )
    const { result } = renderHook(() => useSettings(), { wrapper })
    expect(result.current.isConfigured).toBe(false)
  })

  it('loads auth.role via whoami when configured', async () => {
    const wrapper = ({ children }: { children: ReactNode }) => (
      <SettingsProvider initialConfig={{ apiBaseUrl: 'http://t', authToken: 'tok' }}>{children}</SettingsProvider>
    )
    const { result } = renderHook(() => useSettings(), { wrapper })
    expect(result.current.isConfigured).toBe(true)
    await waitFor(() => expect(result.current.auth?.role).toBe('owner'))
  })

  it('gemmer et ryddet token ved logout', async () => {
    const set = vi.fn().mockResolvedValue(true)
    vi.stubGlobal('jarvisDesk', { config: { get: vi.fn(), set } })
    try {
      const wrapper = ({ children }: { children: ReactNode }) => (
        <SettingsProvider initialConfig={{ apiBaseUrl: 'http://t', authToken: 'tok' }}>{children}</SettingsProvider>
      )
      const { result } = renderHook(() => useSettings(), { wrapper })
      await act(async () => { await result.current.update({ authToken: null }) })
      expect(set).toHaveBeenCalledWith({ apiBaseUrl: 'http://t', authToken: null })
      expect(result.current.isConfigured).toBe(false)
    } finally {
      vi.unstubAllGlobals()
    }
  })

  describe('lokalt paste-indhold og log ud', () => {
    const wrapper = ({ children }: { children: ReactNode }) => (
      <SettingsProvider initialConfig={{ apiBaseUrl: 'http://t', authToken: 'tok' }}>{children}</SettingsProvider>
    )

    it('log ud (token ryddes) rydder det varige paste-lager for ALLE konti', async () => {
      const a = getLocalPasteStore('http://t|u1', true)
      const b = getLocalPasteStore('http://t|u2', true)
      await a.put('x\n'.repeat(30))
      await b.put('y\n'.repeat(30))
      const { result } = renderHook(() => useSettings(), { wrapper })
      await act(async () => { await result.current.update({ authToken: null }) })
      await waitFor(async () => {
        expect(await getLocalPasteStore('http://t|u1', true).list()).toEqual([])
        expect(await getLocalPasteStore('http://t|u2', true).list()).toEqual([])
      })
    })

    it('en almindelig indstillingsændring rører ikke paste-lageret', async () => {
      const a = getLocalPasteStore('http://t|u1', true)
      await a.put('x\n'.repeat(30))
      const { result } = renderHook(() => useSettings(), { wrapper })
      await act(async () => { await result.current.update({ defaultModel: 'anden-model' }) })
      await new Promise((r) => setTimeout(r, 50))
      expect(await getLocalPasteStore('http://t|u1', true).list()).toHaveLength(1)
    })
  })
})
