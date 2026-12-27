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
    const pastes = getLocalPasteStore(`${apiBaseUrl}|u1`, true)
    const saved = await pastes.put('private paste')
    expect(saved.durable).toBe(true)
    act(() => reportUnauthorized({ apiBaseUrl, authToken: 'test-token' }))
    await waitFor(() => expect(result.current.isConfigured).toBe(false))
    expect(readBrowserConfig().authToken).toBeNull()
    await waitFor(async () => expect(await getLocalPasteStore(`${apiBaseUrl}|u1`, true).get(saved.paste.localId)).toBeNull())
  })

  it('keeps a newer PWA login when an old request reports 401', async () => {
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'old-token' })
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.authStatus).toBe('ready'))
    await act(async () => { await result.current.update({ authToken: 'new-token' }) })
    await waitFor(() => expect(result.current.authStatus).toBe('ready'))
    const pastes = getLocalPasteStore(`${apiBaseUrl}|u1`, true)
    const saved = await pastes.put('new session paste')
    expect(saved.durable).toBe(true)
    act(() => reportUnauthorized({ apiBaseUrl, authToken: 'old-token' }))
    expect(result.current.settings?.authToken).toBe('new-token')
    expect(readBrowserConfig().authToken).toBe('new-token')
    expect(await pastes.get(saved.paste.localId)).not.toBeNull()
    act(() => reportUnauthorized({ apiBaseUrl, authToken: 'new-token' }))
    await waitFor(() => expect(result.current.isConfigured).toBe(false))
    await waitFor(async () => expect(await getLocalPasteStore(`${apiBaseUrl}|u1`, true).get(saved.paste.localId)).toBeNull())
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

  it('keeps browser login and private pastes when whoami returns 503', async () => {
    const apiBaseUrl = new URL('/', window.location.origin).toString()
    writeBrowserConfig({ apiBaseUrl, authToken: 'test-token' })
    const pastes = getLocalPasteStore(`${apiBaseUrl}|u1`, true)
    const saved = await pastes.put('private paste during outage')
    vi.mocked(whoami).mockRejectedValue(new StreamError('server', 'HTTP 503', { statusCode: 503 }))
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>
    const { result } = renderHook(() => useSettings(), { wrapper })
    await waitFor(() => expect(result.current.authStatus).toBe('offline'))
    expect(result.current.isConfigured).toBe(true)
    expect(result.current.auth).toBeNull()
    expect(readBrowserConfig().authToken).toBe('test-token')
    expect(await pastes.get(saved.paste.localId)).not.toBeNull()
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

  describe('Electron login recovery', () => {
    const apiBaseUrl = 'https://api.srvlab.dk'
    const wrapper = ({ children }: { children: ReactNode }) => <SettingsProvider>{children}</SettingsProvider>

    function nativeConfig(token = 'old-token') {
      let stored = { apiBaseUrl, authToken: token as string | null, appId: 'installation-1' }
      const get = vi.fn(async () => ({ ...stored }))
      const set = vi.fn(async (cfg: { apiBaseUrl: string; authToken: string | null }) => {
        stored = { ...stored, ...cfg }
        return true
      })
      const clearRejectedAuth = vi.fn(async (rejected: { apiBaseUrl: string; authToken: string }) => {
        if (stored.apiBaseUrl !== rejected.apiBaseUrl || stored.authToken !== rejected.authToken) return false
        stored = { ...stored, authToken: null }
        return true
      })
      vi.stubGlobal('jarvisDesk', { config: { get, set, clearRejectedAuth } })
      return { get, set, clearRejectedAuth, stored: () => stored }
    }

    it('recovers from current whoami 401, relogs in and survives restart', async () => {
      const native = nativeConfig()
      vi.mocked(whoami).mockImplementation(async (cfg) => {
        if (cfg.authToken === 'old-token') throw new StreamError('auth', 'HTTP 401', { statusCode: 401 })
        return { user_id: 'u1', display_name: 'Bjørn', role: 'owner' }
      })
      const abort = vi.fn()
      registerLiveSubscription(abort)
      const first = renderHook(() => useSettings(), { wrapper })
      await waitFor(() => expect(first.result.current.authStatus).toBe('idle'))
      expect(first.result.current.isConfigured).toBe(false)
      expect(first.result.current.auth).toBeNull()
      expect(abort).toHaveBeenCalledTimes(1)
      expect(native.clearRejectedAuth).toHaveBeenCalledWith({ apiBaseUrl, authToken: 'old-token' })
      await waitFor(() => expect(native.stored().authToken).toBeNull())
      expect(native.stored().appId).toBe('installation-1')
      first.unmount()

      const restarted = renderHook(() => useSettings(), { wrapper })
      await waitFor(() => expect(restarted.result.current.settings?.authToken).toBeNull())
      await act(async () => {
        await restarted.result.current.update({ apiBaseUrl, authToken: 'new-token' })
      })
      await waitFor(() => expect(restarted.result.current.auth?.role).toBe('owner'))
      expect(restarted.result.current.authStatus).toBe('ready')
      expect(native.stored().authToken).toBe('new-token')
      expect(native.stored().appId).toBe('installation-1')
      restarted.unmount()
      vi.unstubAllGlobals()
    })

    it('ignores a late 401 from the previous token after a new login', async () => {
      const native = nativeConfig()
      let rejectOld: ((error: Error) => void) | undefined
      vi.mocked(whoami).mockImplementation((cfg) => cfg.authToken === 'old-token'
        ? new Promise((_, reject) => { rejectOld = reject })
        : Promise.resolve({ user_id: 'u2', display_name: 'Ny', role: 'member' }))
      const session = renderHook(() => useSettings(), { wrapper })
      await waitFor(() => expect(rejectOld).toBeDefined())
      await act(async () => { await session.result.current.update({ authToken: 'new-token' }) })
      await waitFor(() => expect(session.result.current.auth?.user_id).toBe('u2'))
      await act(async () => { rejectOld!(new StreamError('auth', 'HTTP 401', { statusCode: 401 })) })
      expect(session.result.current.settings?.authToken).toBe('new-token')
      expect(native.stored().authToken).toBe('new-token')
      expect(native.clearRejectedAuth).not.toHaveBeenCalled()
      session.unmount()
      vi.unstubAllGlobals()
    })

    it.each([
      new StreamError('network', 'offline'),
      new StreamError('network', 'timeout'),
      new StreamError('server', 'HTTP 500', { statusCode: 500 }),
      new StreamError('server', 'HTTP 503', { statusCode: 503 }),
    ])('keeps native credentials on %s', async (error) => {
      const native = nativeConfig()
      vi.mocked(whoami).mockRejectedValue(error)
      const session = renderHook(() => useSettings(), { wrapper })
      await waitFor(() => expect(session.result.current.authStatus).toBe('offline'))
      expect(session.result.current.isConfigured).toBe(true)
      expect(native.stored().authToken).toBe('old-token')
      expect(native.clearRejectedAuth).not.toHaveBeenCalled()
      session.unmount()
      vi.unstubAllGlobals()
    })
  })
})
