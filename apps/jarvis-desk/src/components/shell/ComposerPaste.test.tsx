/**
 * Kæden: Composer → lokalt lager → sync → afsendt besked → rendering.
 *
 * Ingen af leddene er mocket: ÆGTE Composer, ÆGTE IndexedDB (fake-indexeddb), ÆGTE
 * `apiFetch`/`localPasteStore`/`pasteSync`/`pasteResolution`. Kun netværket er simuleret
 * (`fetch` → en lille in-memory `/paste`-server), fordi det er den eksterne grænse.
 */
import 'fake-indexeddb/auto'
import { IDBFactory } from 'fake-indexeddb'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('../../lib/api', async () => {
  const real = await vi.importActual<Record<string, unknown>>('../../lib/api')
  return { ...real, uploadAttachment: vi.fn(), getVisibleProviders: vi.fn() }
})
import { getVisibleProviders } from '../../lib/api'

import { Composer } from './Composer'
import { PasteReferenceChip } from '../rich/PasteReferenceChip'
import { PermissionProvider } from '../../contexts/PermissionContext'
import { SettingsContext, type SettingsContextValue } from '../../contexts/SettingsContext'
import { draftKeyFor } from '../../lib/composerPrefs'
import { getLocalPasteStore, pasteScopeFor, resetPasteStores } from '../../lib/pasteScope'
import { purgeAllLocalPastes } from '../../lib/localPasteStore'

const cfg = { apiBaseUrl: 'http://x', authToken: 't' }
const SCOPE = pasteScopeFor(cfg.apiBaseUrl, 'u1')
const DRAFT = `paste:${draftKeyFor('chat')}`
const stor = (c = 'a') => `${c} en linje med indhold\n`.repeat(30)

function settings(role: 'owner' | 'member', userId = 'u1'): SettingsContextValue {
  return {
    auth: { role, user_id: userId, canonical_user_id: userId, display_name: 'T' },
  } as unknown as SettingsContextValue
}

// ── simuleret server ─────────────────────────────────────────────────────────
interface Server { pastes: Map<string, string>; calls: Array<{ method: string; path: string }>; mode: 'ok' | 'toolarge' }
function installServer(): Server {
  const srv: Server = { pastes: new Map(), calls: [], mode: 'ok' }
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'
    if (!url.pathname.startsWith('/paste')) return json({})
    srv.calls.push({ method, path: url.pathname })
    if (method === 'POST') {
      if (srv.mode === 'toolarge') return json({ detail: 'too large' }, 413)
      const text = (JSON.parse(String(init?.body)) as { text: string }).text
      const id = 'srv' + [...text].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7).toString(16)
      srv.pastes.set(id, text)
      const n = text.replace(/\n$/, '').split('\n').length
      return json({ paste_id: id, reference: `[paste:${id} +${n} linjer]`, line_count: n })
    }
    const id = decodeURIComponent(url.pathname.split('/')[2] ?? '')
    const text = srv.pastes.get(id)
    return text === undefined
      ? json({ detail: 'Paste not found' }, 404)
      : json({ id, text, line_count: 30, created_at: '' })
  }))
  return srv
}

function mount(opts: { role?: 'owner' | 'member'; withAuth?: boolean; voice?: boolean } = {}) {
  const { role = 'owner', withAuth = true } = opts
  const onSend = vi.fn()
  const ui = (
    <SettingsContext.Provider value={withAuth ? settings(role) : (null as unknown as SettingsContextValue)}>
      <PermissionProvider>
        <Composer
          voiceSupported={opts.voice} onVoice={opts.voice ? vi.fn() : undefined}
          streaming={false} onSend={onSend} onStop={vi.fn()} model="m"
          config={cfg} showPermissions={false} getSessionId={async () => 's1'}
          sessionId="s1" draftKey="chat" isOwner={role === 'owner'}
        />
      </PermissionProvider>
    </SettingsContext.Provider>
  )
  const r = render(ui)
  return { onSend, ui, ...r }
}

const felt = () => screen.getByRole('textbox') as HTMLTextAreaElement
const indsaet = (tekst: string) => fireEvent.paste(felt(), { clipboardData: { getData: () => tekst } })
const send = () => fireEvent.keyDown(felt(), { key: 'Enter' })
const chips = () => document.querySelectorAll<HTMLElement>('.paste-pending')
const posts = (s: Server) => s.calls.filter((c) => c.method === 'POST').length

let server: Server
beforeEach(async () => {
  Object.defineProperty(globalThis, 'indexedDB', { value: new IDBFactory(), configurable: true, writable: true })
  localStorage.clear()
  resetPasteStores()
  await purgeAllLocalPastes()
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  // restoreAllMocks i afterEach nulstiller også vi.fn()-implementeringer — sæt den igen her.
  vi.mocked(getVisibleProviders).mockResolvedValue([])
  server = installServer()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  // Composerens `import().then(getVisibleProviders)` kan nå at køre EFTER oprydningen: mocken
  // skal stadig returnere et løfte, ellers bliver det en ubehandlet afvisning.
  vi.mocked(getVisibleProviders).mockResolvedValue([])
})

describe('indsættelse', () => {
  it.each([false, true])('paste-only draft exposes a working Send button (voice=%s)', async (voice) => {
    const { onSend } = mount({ voice })
    indsaet(stor())
    const button = screen.getByRole('button', { name: /^Send$/ }) as HTMLButtonElement
    expect(button.disabled).toBe(false)
    expect(screen.queryByRole('button', { name: /^Start samtale$/ })).toBeNull()
    fireEvent.click(button)
    await waitFor(() => expect(onSend).toHaveBeenCalledTimes(1))
    expect(onSend.mock.calls[0]![0]).toMatch(/\[paste:/)
    expect(posts(server)).toBe(1)
  })

  it('en stor paste bliver til en chip STRAKS; teksten kommer ikke ind i feltet', async () => {
    mount()
    indsaet(stor())
    expect(chips()).toHaveLength(1) // synkront — ikke efter netværk eller IDB
    expect(chips()[0]!.textContent).toContain('Indsat tekst +30 linjer')
    expect(felt().value).toBe('')
    expect(posts(server)).toBe(0) // intet forlader maskinen ved indsættelse
    await waitFor(async () => {
      expect((await getLocalPasteStore(SCOPE, true).listDraft(DRAFT))[0]?.text).toBe(stor())
    })
  })

  it('en lille paste forbliver inline — ingen chip, intet lager', async () => {
    mount()
    indsaet('kort tekst')
    expect(chips()).toHaveLength(0)
    expect(await getLocalPasteStore(SCOPE, true).listDraft(DRAFT)).toEqual([])
  })

  it('uden identitet (intet lager) forbliver en stor paste inline — indhold mistes aldrig', () => {
    mount({ withAuth: false })
    const e = indsaet(stor()) // ikke afbrudt → browseren indsætter teksten som sædvanligt
    expect(e).toBe(true)
    expect(chips()).toHaveLength(0)
  })
})

describe('genstart før afsendelse', () => {
  it('pasten og dens tilstand genskabes efter en reload', async () => {
    const a = mount()
    indsaet(stor())
    await waitFor(async () => expect(await getLocalPasteStore(SCOPE, true).listDraft(DRAFT)).toHaveLength(1))
    a.unmount()
    resetPasteStores() // en ny JS-runtime: registret er væk, IndexedDB overlever
    mount()
    await waitFor(() => expect(chips()).toHaveLength(1))
    expect(chips()[0]!.dataset.state).toBe('local')
    expect(chips()[0]!.dataset.durable).toBe('true')
  })

  it('en afbrudt upload genskabes som failed og kan prøves igen', async () => {
    const store = getLocalPasteStore(SCOPE, true)
    const { paste } = await store.put(stor(), { draftKey: DRAFT })
    await store.markSyncing(paste.localId) // processen døde midt i en sync
    resetPasteStores()
    // «sync startede for over et minut siden» — ellers regner en ny fane den for levende:
    const gammel = await getLocalPasteStore(SCOPE, true).get(paste.localId)
    expect(gammel?.state).toBe('syncing')
    const nu = Date.now
    vi.spyOn(Date, 'now').mockImplementation(() => nu() + 120_000)
    resetPasteStores() // en NY store (opfanger den skiftede Date.now) — ikke den der blev brugt ovenfor
    mount()
    await waitFor(() => expect(chips()[0]?.dataset.state).toBe('failed'))
    expect(chips()[0]!.textContent).toMatch(/afbrudt/)
  })
})

describe('afsendelse', () => {
  it('uploader præcis én gang og sender referencen — ikke teksten', async () => {
    const { onSend } = mount()
    indsaet(stor())
    fireEvent.change(felt(), { target: { value: 'se her' } })
    send()
    await waitFor(() => expect(onSend).toHaveBeenCalledTimes(1))
    const [besked] = onSend.mock.calls[0] as [string]
    const id = [...server.pastes.keys()][0]!
    expect(besked).toBe(`se her\n\n[paste:${id} +30 linjer]`)
    expect(besked).not.toContain('en linje med indhold')
    expect(posts(server)).toBe(1)
    expect(server.pastes.get(id)).toBe(stor()) // præcis den indsatte tekst
    // kladden er ryddet, men teksten findes stadig LOKALT som cache for den afsendte besked:
    await waitFor(() => expect(chips()).toHaveLength(0))
    expect((await getLocalPasteStore(SCOPE, true).getByServerId(id))?.text).toBe(stor())
  })

  it('flere pastes: rækkefølgen bevares, og to ens pastes uploades som ÉT kald men giver to referencer', async () => {
    const { onSend } = mount()
    indsaet(stor('a'))
    indsaet(stor('b'))
    indsaet(stor('a'))
    await waitFor(() => expect(chips()).toHaveLength(3))
    send()
    await waitFor(() => expect(onSend).toHaveBeenCalledTimes(1))
    const refs = ((onSend.mock.calls[0] as [string])[0]).split('\n').filter(Boolean)
    expect(refs).toHaveLength(3)
    expect(refs[0]).toBe(refs[2])
    expect(refs[0]).not.toBe(refs[1])
    expect(posts(server)).toBe(2)
  })

  it('et dobbelt tryk på send sender beskeden én gang', async () => {
    const { onSend } = mount()
    indsaet(stor())
    send(); send()
    await waitFor(() => expect(onSend).toHaveBeenCalled())
    await new Promise((r) => setTimeout(r, 50))
    expect(onSend).toHaveBeenCalledTimes(1)
    expect(posts(server)).toBe(1)
  })

  it('fjern-knappen fjerner pasten lokalt, og intet uploades', async () => {
    mount()
    indsaet(stor())
    await waitFor(() => expect(chips()).toHaveLength(1))
    fireEvent.click(screen.getByLabelText(/Fjern indsat tekst på 30 linjer/))
    await waitFor(() => expect(chips()).toHaveLength(0))
    await waitFor(async () => expect(await getLocalPasteStore(SCOPE, true).listDraft(DRAFT)).toEqual([]))
    expect(posts(server)).toBe(0)
  })
})

describe('fejl: ingen stille inline-fallback, intet tabt', () => {
  it('serveren afviser (413): beskeden sendes IKKE, teksten bliver, og «Prøv igen» virker', async () => {
    server.mode = 'toolarge'
    const { onSend } = mount()
    indsaet(stor())
    send()
    await waitFor(() => expect(chips()[0]?.dataset.state).toBe('failed'))
    expect(onSend).not.toHaveBeenCalled() // ingen inline-væg
    expect(screen.getByRole('alert').textContent).toMatch(/ikke sendt/)
    expect((await getLocalPasteStore(SCOPE, true).listDraft(DRAFT))[0]?.text).toBe(stor())

    server.mode = 'ok'
    fireEvent.click(screen.getByText('Prøv igen'))
    await waitFor(() => expect(chips()[0]?.dataset.state).toBe('synced'))
    send()
    await waitFor(() => expect(onSend).toHaveBeenCalledTimes(1))
    expect((onSend.mock.calls[0] as [string])[0]).toMatch(/^\[paste:srv[0-9a-f]+ \+30 linjer\]$/)
  })

  it('offline: ingen netværkskald, beskeden bliver; når forbindelsen er tilbage sendes den ÉN gang', async () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    const { onSend } = mount()
    indsaet(stor())
    send()
    await waitFor(() => expect(chips()[0]?.dataset.state).toBe('failed'))
    expect(chips()[0]!.textContent).toMatch(/Offline/)
    expect(posts(server)).toBe(0)
    expect(onSend).not.toHaveBeenCalled()

    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    act(() => { window.dispatchEvent(new Event('online')) })
    await waitFor(() => expect(onSend).toHaveBeenCalledTimes(1))
    expect(posts(server)).toBe(1)
    act(() => { window.dispatchEvent(new Event('online')) }) // et ekstra signal må ikke sende igen
    await new Promise((r) => setTimeout(r, 50))
    expect(onSend).toHaveBeenCalledTimes(1)
  })

  it('offline UDEN at have trykket send: forbindelsen der vender tilbage sender ingenting af sig selv', async () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    const { onSend } = mount()
    indsaet(stor())
    await waitFor(() => expect(chips()).toHaveLength(1))
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    act(() => { window.dispatchEvent(new Event('online')) })
    await new Promise((r) => setTimeout(r, 50))
    expect(onSend).not.toHaveBeenCalled()
    expect(posts(server)).toBe(0)
  })
})

describe('politik: medlem på web persisterer ikke privat tekst', () => {
  it('kun i hukommelsen — og chippen siger det; efter en reload er den væk, ærligt', async () => {
    const a = mount({ role: 'member' })
    indsaet(stor())
    await waitFor(() => expect(chips()).toHaveLength(1))
    expect(chips()[0]!.textContent).toMatch(/kun i hukommelsen/)
    expect(chips()[0]!.dataset.durable).toBe('false')
    a.unmount()
    resetPasteStores()
    mount({ role: 'member' })
    await new Promise((r) => setTimeout(r, 50))
    expect(chips()).toHaveLength(0)
  })
})

describe('rendering af afsendte pastes: lokalt først', () => {
  async function afsendt() {
    const { onSend, unmount } = mount()
    indsaet(stor())
    send()
    await waitFor(() => expect(onSend).toHaveBeenCalledTimes(1))
    unmount()
    const id = [...server.pastes.keys()][0]!
    return id
  }
  const chip = (id: string, role: 'owner' | 'member' = 'owner', user = 'u1') => render(
    <SettingsContext.Provider value={settings(role, user)}>
      <PasteReferenceChip pasteId={id} lineCount={30} config={cfg} />
    </SettingsContext.Provider>,
  )

  it('en paste afsendt herfra vises ved klik UDEN et eneste netværkskald', async () => {
    const id = await afsendt()
    server.calls.length = 0
    chip(id)
    fireEvent.click(screen.getByRole('button', { name: /Indsat tekst/ }))
    await waitFor(() => expect(document.querySelector('.paste-ref-body')?.textContent).toBe(stor()))
    expect(server.calls).toEqual([]) // nul GET
  })

  it('en paste der ikke findes lokalt (anden enhed) hentes med præcis ét GET', async () => {
    server.pastes.set('fremmed', 'fra en anden enhed\n'.repeat(30))
    chip('fremmed')
    fireEvent.click(screen.getByRole('button', { name: /Indsat tekst/ }))
    await waitFor(() => expect(document.querySelector('.paste-ref-body')?.textContent).toContain('fra en anden enhed'))
    expect(server.calls.filter((c) => c.method === 'GET')).toHaveLength(1)
  })

  it('en ANDEN konto kan ikke få min lokale tekst — den hentes (og afvises) via serveren', async () => {
    const id = await afsendt()
    server.pastes.delete(id) // serveren håndhæver scope: den anden konto får 404
    server.calls.length = 0
    chip(id, 'owner', 'u2')
    fireEvent.click(screen.getByRole('button', { name: /Indsat tekst/ }))
    await waitFor(() => expect(screen.getByRole('button', { name: /findes ikke længere/ })).toBeTruthy())
    expect(document.querySelector('.paste-ref-body')).toBeNull()
    expect(server.calls.filter((c) => c.method === 'GET')).toHaveLength(1)
  })

  it('tastatur/ARIA: aria-expanded følger udfoldningen', async () => {
    const id = await afsendt()
    chip(id)
    const knap = screen.getByRole('button', { name: /Indsat tekst/ })
    expect(knap.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(knap)
    await waitFor(() => expect(knap.getAttribute('aria-expanded')).toBe('true'))
    fireEvent.click(knap)
    expect(knap.getAttribute('aria-expanded')).toBe('false')
  })
})
