import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { SettingsProvider } from '../contexts/SettingsContext'
import { useSettings } from '../hooks/useSettings'
import { Sidebar } from '../components/shell/Sidebar'
import { livesInHousehold } from '../../../mobile/src/lib/household'
import { isHouseholdRole } from '../lib/householdViewer'
import { emitZone } from '../lib/coworkZone'
import { CoworkView } from './CoworkView'

vi.mock('../lib/tokenRenewal', () => ({ fornyOmNoedvendigt: vi.fn().mockResolvedValue(null) }))
vi.mock('../hooks/useSessions', () => ({ useSessions: () => ({ sessions: [], activeId: null }) }))
vi.mock('../hooks/useStream', () => ({ useStreamUdsnit: () => null }))
vi.mock('../hooks/useCoworkData', () => ({ useCoworkData: () => ({}) }))
vi.mock('../components/shell/Klokke', () => ({ Klokke: () => null }))
vi.mock('../lib/api', async original => ({
  ...await original<typeof import('../lib/api')>(),
  getActiveRuns: vi.fn().mockResolvedValue([]),
}))

const config = { apiBaseUrl: 'https://one.invalid', authToken: 'test-a' }
const label = 'Sansernes arkiv'
const summary = { count: 7, latest_minute: '2026-10-10T09:30:00+00:00', description: 'privat' }
const request = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>()
let update: ReturnType<typeof useSettings>['update']
let identity = { user_id: 'a', role: 'owner' }
function Work() {
  const settings = useSettings()
  update = settings.update
  return <>
    <Sidebar surface="cowork" onSurface={() => {}} userName="Prøve" />
    <CoworkView currentUserId={settings.auth?.user_id} role={settings.auth?.role} />
  </>
}
function start() {
  return render(<SettingsProvider initialConfig={config}><Work /></SettingsProvider>)
}

beforeEach(() => {
  emitZone('household')
  identity = { user_id: 'a', role: 'owner' }
  vi.stubEnv('VITE_HOUSEHOLD_SENSES', '1')
  request.mockReset().mockResolvedValue(Response.json(summary))
  vi.stubGlobal('fetch', (url: string, init?: RequestInit) =>
    url.endsWith('/api/whoami') ? Promise.resolve(Response.json(identity)) : request(url, init))
})
afterEach(() => {
  cleanup()
  emitZone('mc')
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe('Arbejdes husstandsvisning', () => {
  it('følger mobilens rollegrænse', () => {
    for (const role of ['owner', 'partner', 'member', 'guest'] as const) {
      expect(isHouseholdRole(role)).toBe(livesInHousehold({ role }))
    }
  })

  it.each(['owner', 'partner'])('går fra menu til autoriseret metadata-GET som %s', async role => {
    identity.role = role
    emitZone('system')
    // Start med menuen, så Systemstatus aldrig behøver at hente egne data.
    const menu = render(<SettingsProvider initialConfig={config}>
      <Sidebar surface="cowork" onSurface={() => {}} userName="Prøve" />
    </SettingsProvider>)
    fireEvent.click(await screen.findByRole('button', { name: label }))
    expect(request).not.toHaveBeenCalled()
    menu.unmount()
    const { container } = start()
    expect(await screen.findByText('7 de seneste 30 dage')).toBeVisible()
    expect(container.querySelector('time')).toHaveAttribute('datetime', '2026-10-10T09:30:00.000Z')
    expect(container.innerHTML).not.toContain('privat')
    expect(request).toHaveBeenCalledTimes(1)
    expect(request).toHaveBeenCalledWith(config.apiBaseUrl + '/companion/senses/summary', expect.objectContaining({
      method: 'GET', cache: 'no-store', headers: expect.objectContaining({ Authorization: 'Bearer test-a' }),
    }))
  })

  it.each(['guest', 'member', 'external_peer', 'other', 'owner'])('afviser direkte åbning som %s eller ved slukket flag', async role => {
    if (role === 'owner') vi.stubEnv('VITE_HOUSEHOLD_SENSES', undefined)
    identity.role = role
    await act(async () => { start() })
    expect(screen.queryByText(label)).toBeNull()
    expect(request).not.toHaveBeenCalled()
  })

  it.each([403, 404, 503])('skjuler arkivet ved HTTP %i uden at gengive fejlen', async status => {
    request.mockResolvedValue(Response.json({ detail: 'privat' }, { status }))
    const { container } = start()
    expect(await screen.findByText('Visningen er ikke tilgængelig.')).toBeVisible()
    expect(container.querySelector('time')).toBeNull()
    expect(container.innerHTML).not.toContain('privat')
    expect(request).toHaveBeenCalledTimes(1)
  })

  it('rydder et synligt svar ved skift og kasserer sene svar fra andre brugere og servere', async () => {
    const { container } = start()
    await screen.findByText('7 de seneste 30 dage')
    let finish!: (response: Response) => void
    request.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
    identity = { user_id: 'b', role: 'partner' }
    await act(async () => update({ authToken: 'test-b' }))
    expect(container.querySelector('time')).toBeNull()
    expect(request).toHaveBeenCalledTimes(2)
    const pending = request.mock.calls[1]![1]!.signal
    request.mockResolvedValueOnce(Response.json({ detail: 'privat' }, { status: 403 }))
    await act(async () => update({ apiBaseUrl: 'https://two.invalid' }))
    expect(pending?.aborted).toBe(true)
    expect(request.mock.calls[2]![0]).toBe('https://two.invalid/companion/senses/summary')
    await act(async () => finish(Response.json(summary)))
    expect(screen.getByText('Visningen er ikke tilgængelig.')).toBeVisible()
    expect(container.querySelector('time')).toBeNull()
    identity = { user_id: 'c', role: 'member' }
    await act(async () => update({ authToken: 'test-c' }))
    expect(screen.queryByText(label)).toBeNull()
    expect(request).toHaveBeenCalledTimes(3)
  })

  it('tømmer straks ved fokus, genvaliderer og holder lukket ved 403', async () => {
    const { container, unmount } = start()
    await screen.findByText('7 de seneste 30 dage')
    let finish!: (response: Response) => void
    request.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
    fireEvent.focus(window)
    expect(container.querySelector('time')).toBeNull()
    expect(screen.getByText('Henter oversigt…')).toBeVisible()
    await act(async () => finish(Response.json({ detail: 'privat' }, { status: 403 })))
    expect(screen.getByText('Visningen er ikke tilgængelig.')).toBeVisible()
    expect(container.innerHTML).not.toContain('privat')
    unmount()
    fireEvent.focus(window)
    expect(request).toHaveBeenCalledTimes(2)
  })

  it('kasserer et sent svar mens siden er skjult og genvaliderer ved synlighed', async () => {
    const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
    try {
      let finish!: (response: Response) => void
      request.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
      const { container } = start()
      await screen.findByText('Henter oversigt…')
      hidden.mockReturnValue(true)
      fireEvent(document, new Event('visibilitychange'))
      expect(request.mock.calls[0]![1]?.signal?.aborted).toBe(true)
      await act(async () => finish(Response.json(summary)))
      fireEvent.focus(window)
      expect(request).toHaveBeenCalledTimes(1)
      expect(container.querySelector('time')).toBeNull()
      hidden.mockReturnValue(false)
      request.mockResolvedValueOnce(Response.json({ count: 0, latest_minute: null }))
      fireEvent(document, new Event('visibilitychange'))
      expect(await screen.findByText('Ingen registrerede synsindtryk.')).toBeVisible()
      expect(request).toHaveBeenCalledTimes(2)
    } finally { hidden.mockRestore() }
  })

  it('lukker straks ved logout', async () => {
    const { container } = start()
    await screen.findByText('7 de seneste 30 dage')
    await act(async () => update({ authToken: null }))
    expect(container.querySelector('time')).toBeNull()
    expect(screen.queryByText(label)).toBeNull()
    expect(request).toHaveBeenCalledTimes(1)
  })

  it('bruger aldrig den tidligere rolle under ny login-kontrol', async () => {
    const { container } = start()
    await screen.findByText('7 de seneste 30 dage')
    vi.stubGlobal('fetch', (url: string, init: RequestInit) =>
      url.endsWith('/api/whoami') ? new Promise(() => {}) : request(url, init))
    await act(async () => update({ authToken: 'test-d' }))
    await waitFor(() => expect(container.querySelector('time')).toBeNull())
    expect(screen.queryByText(label)).toBeNull()
    expect(request).toHaveBeenCalledTimes(1)
  })
})
