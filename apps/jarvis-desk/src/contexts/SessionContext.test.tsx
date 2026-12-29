import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import type { ReactNode } from 'react'
import { renderHook, act, waitFor } from '@testing-library/react'
import { SessionProvider, mergeServer } from './SessionContext'
import { getSession, createSession } from '../lib/api'
import { useSessions } from '../hooks/useSessions'

const userMsg = (id: string, text: string) => ({ id, role: 'user' as const, content: [{ type: 'text' as const, text }], created_at: 'now', parent_id: null })
const asstMsg = (id: string, text: string) => ({ id, role: 'assistant' as const, content: [{ type: 'text' as const, text }], created_at: 'now', parent_id: null })
const toolMsg = (id: string) => ({ id, role: 'tool' as const, content: [{ type: 'text' as const, text: 'tool-resultat' }], created_at: 'now', parent_id: null })

describe('mergeServer afdublering', () => {
  /** Bjørn 15/11-2026: «Kun fjern bruger beskeden der skrives af systemet.
   *  Hvis brugeren selv skriver skal den blive stående». Skelnen er `user_id`:
   *  runneren skriver rutinens opgave-linje med tomt felt, mennesket skriver
   *  sit eget id. Reglen ligger her fordi ALLE flader — også ChatView — henter
   *  deres beskeder gennem denne funktion. */
  it('skjuler en bruger-besked som systemet skrev, men beholder brugerens egen', () => {
    const server = [
      { ...userMsg('srv-sys', 'SYSTEM-OPGAVE: tjek vejret'), user_id: '' },
      { ...asstMsg('srv-a', 'Det regner.') },
      { ...userMsg('srv-egen', 'kan du tjekke igen?'), user_id: 'bjorn' },
    ]

    const merged = mergeServer([], server)

    expect(merged.some((m) => m.id === 'srv-sys')).toBe(false)
    expect(merged.some((m) => m.id === 'srv-egen')).toBe(true)
    // Assistentens svar er urørt — kun ROLLEN 'user' med tomt felt rammes.
    expect(merged.some((m) => m.id === 'srv-a')).toBe(true)
  })

  it('fjerner ikke den optimistiske besked — den har intet user_id endnu', () => {
    const local = [{ ...userMsg('u-42', 'mit eget ord'), clientStatus: 'optimistic_user' as const }]

    const merged = mergeServer(local, [])

    expect(merged.some((m) => m.id === 'u-42')).toBe(true)
  })

  it('fjerner tomme blokindeks fra hentede beskeder før de vises', () => {
    const server = [{ ...asstMsg('a-hole', 'svar'),
      content: [null, { type: 'text' as const, text: 'svar' }] as never }]
    const merged = mergeServer([], server)
    expect(merged[0]!.content).toEqual([{ type: 'text' as const, text: 'svar' }])
  })

  it('beholder array- og beskedreferencer når serverens transcript er uændret', () => {
    const local = [
      { ...userMsg('u-1', 'hej'), clientStatus: 'server_confirmed' as const },
      { ...asstMsg('a-1', 'svar'), clientStatus: 'server_confirmed' as const },
    ]
    const server = [userMsg('u-1', 'hej'), asstMsg('a-1', 'svar')]

    const merged = mergeServer(local, server)

    expect(merged).toBe(local)
    expect(merged[0]).toBe(local[0])
    expect(merged[1]).toBe(local[1])
  })

  it('dropper optimistisk bruger-besked når serveren har indhentet svaret (ingen dublet før+efter)', () => {
    const local = [{ ...userMsg('u-123', 'hej'), clientStatus: 'optimistic_user' as const }]
    // Serveren har persisteret BÅDE bruger-beskeden (andet id!) OG svaret
    const server = [userMsg('srv-u', 'hej'), asstMsg('srv-a', 'svar')]
    const merged = mergeServer(local, server)
    expect(merged.filter((m) => m.role === 'user').length).toBe(1) // kun serverens kopi
  })

  it('afdublerer på indhold mens svaret stadig streamer (server har bruger-besked, intet svar endnu)', () => {
    const local = [{ ...userMsg('u-9', 'spørgsmål'), clientStatus: 'optimistic_user' as const }]
    const server = [userMsg('srv-u', 'spørgsmål')]
    const merged = mergeServer(local, server)
    expect(merged.filter((m) => m.role === 'user').length).toBe(1)
  })

  it('beholder optimistisk besked som bro når serveren slet ikke har den endnu', () => {
    const local = [{ ...userMsg('u-7', 'ny'), clientStatus: 'optimistic_user' as const }]
    const merged = mergeServer(local, [])
    expect(merged.some((m) => m.id === 'u-7')).toBe(true) // må ikke blank-forsvinde
  })

  it('BEVARER streamet svar mens en tool-runde stadig kører (transcript slutter på tool)', () => {
    // Regression (Bjørn 2026-06-23 "svar lander → forsvinder"): midt i et multi-
    // runde tool-tur står serverens transcript [user, assistant(mellem), tool, tool]
    // mens det ENDELIGE svar streamer i broen. Før droppede serverCaught_up (sidste
    // IKKE-tool = assistant(mellem)) broen → svaret forsvandt. Nu: slutter på en
    // tool → turen kører → broen SKAL overleve.
    const local = [{ ...asstMsg('a-final', 'det endelige svar'), clientStatus: 'server_missing_keep_stream' as const }]
    const server = [userMsg('srv-u', 'spm'), asstMsg('srv-a-mid', 'lad mig tjekke'), toolMsg('srv-t1'), toolMsg('srv-t2')]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'a-final')).toBe(true) // broen overlever
  })

  it('dropper broen når turen ER færdig (transcript slutter på den persisterede assistant)', () => {
    const local = [{ ...asstMsg('a-final', 'svar'), clientStatus: 'server_missing_keep_stream' as const }]
    const server = [userMsg('srv-u', 'spm'), toolMsg('srv-t1'), asstMsg('srv-a', 'svar')]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'a-final')).toBe(false) // serverens rensede version overtager
    expect(merged.filter((m) => m.role === 'assistant').length).toBe(1)
  })

  it('BEVARER tool-kortene når broen droppes (serveren gemmer KUN tekst) — Bjørn 9. jul', () => {
    // Roden til "tool result forsvinder når svaret lander": serveren persisterer kun tekst
    // (content → stringToBlocks), aldrig tool_use/tool_result. Når broen (m. de streamede tool-
    // blokke) droppes til serverens tekst-kopi, forsvandt tool-kortene. Nu flettes de ind.
    const bridge = {
      id: 'a-final', role: 'assistant' as const, created_at: 'now', parent_id: null,
      clientStatus: 'server_missing_keep_stream' as const,
      content: [
        { type: 'tool_use', id: 'tu-1', name: 'bash', input: {}, status: 'done', result: 'ok' },
        { type: 'text' as const, text: 'svaret' },
      ] as unknown as { type: 'text'; text: string }[],
    }
    const server = [userMsg('srv-u', 'spm'), asstMsg('srv-a', 'svaret')] // server = KUN tekst
    const merged = mergeServer([bridge], server)
    expect(merged.some((m) => m.id === 'a-final')).toBe(false)   // broen droppet
    const srv = merged.find((m) => m.id === 'srv-a')!
    const types = (srv.content as Array<{ type: string }>).map((b) => b.type)
    expect(types).toContain('tool_use')  // tool-kortet overlevede i serverens besked
    expect(types).toContain('text')
    expect(types.indexOf('tool_use')).toBeLessThan(types.indexOf('text')) // tool FØR svar
  })

  it('bevarer pause_and_ask ved skiftet fra live-card til den afsluttende servertekst', () => {
    const pauseResult = JSON.stringify({
      kind: 'pause_and_ask',
      question: 'Skal jeg fortsætte?',
      options: ['Ja', 'Nej'],
      context: '',
      urgency: 'normal',
    })
    const bridge = {
      id: 'a-live', role: 'assistant' as const, created_at: 'now', parent_id: null,
      clientStatus: 'server_missing_keep_stream' as const,
      content: [
        { type: 'tool_use', id: 'ask-1', name: 'pause_and_ask', input: {}, status: 'done', result: pauseResult },
        { type: 'text' as const, text: 'Jeg venter på dit valg.' },
      ] as unknown as { type: 'text'; text: string }[],
    }
    // Persistenslaget kan allerede have et andet tool-kort og kan normalisere
    // den korte slutlinje. Cardet skal stadig flyttes fra live-broen til den
    // afsluttede assistant-besked i stedet for at blinke væk.
    const server = [
      userMsg('srv-u', 'spm'),
      {
        ...asstMsg('srv-a', 'Jeg afventer dit valg.'),
        content: [
          { type: 'tool_use', id: 'other-1', name: 'read_file', input: {}, status: 'done', result: 'ok' },
          { type: 'text' as const, text: 'Jeg afventer dit valg.' },
        ] as unknown as { type: 'text'; text: string }[],
      },
    ]

    const merged = mergeServer([bridge], server)

    expect(merged.some((m) => m.id === 'a-live')).toBe(false)
    const persisted = merged.find((m) => m.id === 'srv-a')!
    const tools = (persisted.content as unknown as Array<{ type: string; name?: string }>)
      .filter((b) => b.type === 'tool_use')
    expect(tools.map((b) => b.name)).toEqual(['pause_and_ask', 'read_file'])
  })

  it('tool-kortene overlever GENTAGNE merges (code mode poller refresh) — Bjørn 9. jul', () => {
    // Roden til at code mode STADIG tabte dem: CodeView poller sessions.refresh gentagne gange.
    // 1. merge injicerede tool-blokke i serverens besked; men 2. merge genopbyggede result fra
    // det friske (tekst-only) server-fetch → wipe. Nu re-injiceres via localToolsByNorm på HVER merge.
    const bridge = {
      id: 'a-final', role: 'assistant' as const, created_at: 'now', parent_id: null,
      clientStatus: 'server_missing_keep_stream' as const,
      content: [
        { type: 'tool_use', id: 'tu-1', name: 'bash', input: {}, status: 'done', result: 'ok' },
        { type: 'text' as const, text: 'svaret' },
      ] as unknown as { type: 'text'; text: string }[],
    }
    const server = [userMsg('srv-u', 'spm'), asstMsg('srv-a', 'svaret')] // KUN tekst
    const first = mergeServer([bridge], server)
    // 2. merge: lokal = første merges resultat (m. injicerede tools); friskt server-fetch = tekst-only
    const second = mergeServer(first, server)
    const srv = second.find((m) => m.id === 'srv-a')!
    const types = (srv.content as Array<{ type: string }>).map((b) => b.type)
    expect(types).toContain('tool_use') // overlever ANDEN merge (var buggen i code mode)
    // ingen dublering: præcis én tool_use
    expect(types.filter((t) => t === 'tool_use').length).toBe(1)
  })

  // REGRESSION (Bjørn 2026-06-29, "3 svar lander samtidig"): bro-kopi + serverens
  // persisterede kopi af SAMME run skal kollapse til ÉT svar — også når serverens
  // transcript transient slutter på en tool (næste runde startede) så serverCaughtUp
  // er false. Tidligere holdt vi broen ved siden af serverens kopi → dublet.
  it('RUN-DEDUP: bro + serverens persisterede kopi af samme run kollapser til ÉT (selv med tool-hale)', () => {
    const local = [{ ...asstMsg('a-run1', 'her er svaret'), clientStatus: 'server_missing_keep_stream' as const }]
    // Serveren HAR persisteret det samme svar, men en ny runde startede → tool-hale.
    const server = [userMsg('srv-u', 'spm'), asstMsg('srv-a', 'her er svaret'), toolMsg('srv-t1'), toolMsg('srv-t2')]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'a-run1')).toBe(false) // broen droppet — samme svar er persisteret
    // Kun ÉN kopi af svaret (serverens), ingen dublet.
    expect(merged.filter((m) => m.role === 'assistant' && (m.content[0] as { text: string }).text === 'her er svaret').length).toBe(1)
  })

  // En tool-tur-afsluttende transcript (slutter på tool) hvor broens svar IKKE
  // matcher noget persisteret (det er det ENDELIGE svar, server har kun mellem-
  // rundens tekst) må stadig BEVARE broen — ingen falsk drop.
  it('RUN-DEDUP: distinkt endeligt svar bevares når serveren kun har mellem-rundens tekst', () => {
    const local = [{ ...asstMsg('a-final', 'det endelige svar'), clientStatus: 'server_missing_keep_stream' as const }]
    const server = [userMsg('srv-u', 'spm'), asstMsg('srv-mid', 'lad mig tjekke'), toolMsg('srv-t1')]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'a-final')).toBe(true) // distinkt svar → broen bevares
  })

  // Whitespace-variation mellem bro (rå stream) og server (normaliseret) må stadig
  // genkendes som samme svar → drop broen.
  it('RUN-DEDUP: normaliserer whitespace så rå bro matcher serverens rensede kopi', () => {
    const local = [{ ...asstMsg('a-ws', 'linje  et\n\nlinje to'), clientStatus: 'server_missing_keep_stream' as const }]
    const server = [userMsg('srv-u', 'spm'), asstMsg('srv-a', 'linje et linje to'), toolMsg('srv-t1')]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'a-ws')).toBe(false) // whitespace-normaliseret match → droppet
  })

  it('serverens content_json-baserede tool-kort overlever merge uden lokal re-injektion — Bjørn 9. jul', () => {
    // Server leverer nu FULDE blokke (via messageToBlocks i getSession) →
    // mergeServer skal bevare dem, ikke wipe dem til tekst.
    const server = [
      userMsg('srv-u', 'spm'),
      { id: 'srv-a', role: 'assistant' as const, created_at: 'now', parent_id: null,
        content: [
          { type: 'tool_use', id: 'toolu_1', name: 'bash', input: {}, status: 'done', result: 'ok' },
          { type: 'text' as const, text: 'svaret' },
        ] as unknown as { type: 'text'; text: string }[] },
    ]
    const merged = mergeServer([], server)
    const srv = merged.find((m) => m.id === 'srv-a')!
    const types = (srv.content as Array<{ type: string }>).map((b) => b.type)
    expect(types).toContain('tool_use')
  })
})

vi.mock('../lib/api', () => ({
  listSessions: vi.fn().mockResolvedValue([{ id: 's1', title: 'T', updated_at: 'x' }]),
  getSession: vi.fn().mockResolvedValue({ session: { id: 's1', title: 'T', updated_at: 'x' }, messages: [] }),
  createSession: vi.fn().mockResolvedValue({ id: 's2', title: 'Ny', updated_at: 'x' }),
}))

const cfg = { apiBaseUrl: 'http://t', authToken: 't' }
const wrapper = ({ children }: { children: ReactNode }) => (
  <SessionProvider config={cfg}>{children}</SessionProvider>
)

describe('SessionContext reconcile', () => {
  it('appendOptimistic shows user message immediately', async () => {
    const { result } = renderHook(() => useSessions(), { wrapper })
    await act(async () => { result.current.select('s1') })
    act(() => {
      result.current.appendOptimistic({ id: 'u-1', role: 'user', content: [{ type: 'text' as const, text: 'hej' }], created_at: 'now', parent_id: null })
    })
    expect(result.current.messages.some((m) => m.id === 'u-1')).toBe(true)
  })

  it('reconcile keeps stream blocks when server load is missing the message (no blank)', async () => {
    const { result } = renderHook(() => useSessions(), { wrapper })
    await act(async () => { result.current.select('s1') })
    act(() => {
      result.current.reconcile({ id: 'a-temp', role: 'assistant', content: [{ type: 'text' as const, text: 'svar' }], created_at: 'now', parent_id: null })
    })
    // server-load returnerer tom (race) — beskeden må IKKE forsvinde
    await act(async () => { await result.current.refresh() })
    const survived = result.current.messages.some(
      (m) => m.role === 'assistant' && m.content[0]?.type === 'text' && (m.content[0] as { text: string }).text === 'svar',
    )
    expect(survived).toBe(true)
  })

  it('loads sessions on mount', async () => {
    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(result.current.sessions.length).toBe(1))
  })
})

// ── Tilladelses-arven ved «ny samtale» (9/11-2026) ───────────────────────
//
// Maalt i drift: en code-samtale oprettet 13:01:33 stod `ask`, selv om den
// forrige var sat til `trust` to minutter tidligere. Den rejste syv
// godkendelses-kort for rene laesekald. Aarsagen var ikke serveren — den læser
// `inherit_from` korrekt — men at `create()` kaldte `createSession` uden
// foraelderen, saa feltet var tomt og arven (som findes og er testet i
// `test_session_permission.py`) aldrig blev brugt. En mekanisme hvis
// indgangsbetingelse intet kunne opfylde.
describe('SessionContext create — tilladelses-arven', () => {
  beforeEach(() => { vi.clearAllMocks() })

  it('sender den aktive samtale med, saa den nye kan arve fuld adgang', async () => {
    const { result } = renderHook(() => useSessions(), { wrapper })
    await act(async () => { result.current.select('s1') })
    await act(async () => { await result.current.create('Ny', 'code') })
    expect(createSession).toHaveBeenCalledWith(cfg, 'Ny', 'code', 's1')
  })

  it('sender ingen foraelder naar ingen samtale er valgt — serveren svarer saa ask', async () => {
    const { result } = renderHook(() => useSessions(), { wrapper })
    await act(async () => { await result.current.create('Ny', 'chat') })
    expect(createSession).toHaveBeenCalledWith(cfg, 'Ny', 'chat', null)
  })
})

/**
 * Bjørn 18/10-2026: «hvis jeg skifter fra code mode til chat mode skifter
 * chatview ikk til enten den sidste aktive session i chat mode eller ny chat
 * skærmen, og omvendt».
 *
 * `activeId` er fælles for begge flader, så et rent fladeskift lod samtalen stå.
 * Testen kræver at fladen tager sin EGEN samtale med — og at en mode uden en
 * husket samtale lander på den NYE chat, ikke på den man kom fra.
 */
describe('skiftMode — samtalen følger fladen', () => {
  beforeEach(() => {
    // Nøglerne er delte mellem tests (jsdom'en lever videre). Uden ryddet
    // localStorage ville en husket samtale fra en tidligere test lække ind.
    localStorage.clear()
  })

  // `mockResolvedValue` erstatter mockens implementering for RESTEN af filen,
  // ikke kun for denne test. Uden denne genopretning arver de ældre
  // gendannelses-tests nedenfor min to-samtale-liste og timer ud på et id de
  // aldrig fik. Målt 18/10-2026: to tests der ellers var grønne.
  afterEach(async () => {
    const { listSessions } = await import('../lib/api')
    vi.mocked(listSessions).mockResolvedValue([{ id: 's1', title: 'T', updated_at: 'x' }] as never)
  })

  it('tager den sidste samtale i den mode man kommer TIL — ikke den man forlod', async () => {
    const { listSessions } = await import('../lib/api')
    vi.mocked(listSessions).mockResolvedValue([
      { id: 'c1', title: 'Chat', updated_at: 'x', kind: 'chat' },
      { id: 'k1', title: 'Kode', updated_at: 'x', kind: 'code' },
    ] as never)

    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(result.current.sessions.length).toBe(2))

    // Stå i chat-samtalen.
    await act(async () => { result.current.select('c1') })
    expect(result.current.activeId).toBe('c1')

    // Skift til code: ingen kode-samtale husket endnu → NY chat, ikke c1.
    await act(async () => { result.current.skiftMode('chat', 'code') })
    expect(result.current.activeId).toBeNull()

    // Vælg kode-samtalen, og skift tilbage: nu skal c1 komme igen.
    await act(async () => { result.current.select('k1') })
    await act(async () => { result.current.skiftMode('code', 'chat') })
    expect(result.current.activeId).toBe('c1')
  })

  it('genopstår ikke på en slettet samtale — den falder tilbage til ny chat', async () => {
    const { listSessions } = await import('../lib/api')
    vi.mocked(listSessions).mockResolvedValue([
      { id: 'c1', title: 'Chat', updated_at: 'x', kind: 'chat' },
    ] as never)

    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(result.current.sessions.length).toBe(1))

    // Husk en samtale i code-sporet som ikke findes i listen længere.
    localStorage.setItem('jarvis-desk:activeSession:code', 'slettet-kode-samtale')
    await act(async () => { result.current.select('c1') })
    await act(async () => { result.current.skiftMode('chat', 'code') })

    expect(result.current.activeId).toBeNull()
  })

  it('gør intet når man bliver i samme mode', async () => {
    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(result.current.sessions.length).toBe(1))
    await act(async () => { result.current.select('s1') })
    await act(async () => { result.current.skiftMode('chat', 'chat') })
    expect(result.current.activeId).toBe('s1')
  })
})

// ---------------------------------------------------------------------------
// Session-listen skal opdatere UDEN et fladeskift (8/9-2026)
//
// Bjørn: «jeg skal trykke over på cowork og tilbage før den opdatere den nye
// sessioner i panelet». Listen blev hentet én gang ved mount og aldrig igen —
// et fladeskift gen-monterede provideren, og DET var opdateringen.
// ---------------------------------------------------------------------------

describe('session-listen opdaterer af sig selv', () => {
  it('henter listen igen når vinduet får fokus', async () => {
    const { listSessions } = await import('../lib/api')
    const spy = vi.mocked(listSessions)
    spy.mockClear()
    renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(spy).toHaveBeenCalled())
    const foer = spy.mock.calls.length

    await act(async () => { window.dispatchEvent(new Event('focus')) })
    await waitFor(() => expect(spy.mock.calls.length).toBeGreaterThan(foer))
  })

  it('henter listen igen når fanen bliver synlig', async () => {
    const { listSessions } = await import('../lib/api')
    const spy = vi.mocked(listSessions)
    spy.mockClear()
    renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(spy).toHaveBeenCalled())
    const foer = spy.mock.calls.length

    await act(async () => { document.dispatchEvent(new Event('visibilitychange')) })
    await waitFor(() => expect(spy.mock.calls.length).toBeGreaterThan(foer))
  })

  it('refresh henter OGSÅ listen, ikke kun beskederne', async () => {
    const { listSessions } = await import('../lib/api')
    const spy = vi.mocked(listSessions)
    spy.mockClear()
    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(spy).toHaveBeenCalled())
    const foer = spy.mock.calls.length

    // Ingen aktiv session: før fiksningen returnerede refresh med det samme
    // og rørte aldrig listen — så en netop oprettet session blev usynlig.
    await act(async () => { await result.current.refresh() })
    expect(spy.mock.calls.length).toBeGreaterThan(foer)
  })

  it('hyppige besked-polls henter samtalen hver gang, men begrænser session-listen', async () => {
    const { listSessions, getSession } = await import('../lib/api')
    const list = vi.mocked(listSessions)
    const session = vi.mocked(getSession)
    list.mockClear()
    session.mockClear()
    localStorage.clear()
    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(list).toHaveBeenCalled())
    await act(async () => { result.current.select('s1') })
    const listFoer = list.mock.calls.length
    const sessionFoer = session.mock.calls.length

    await act(async () => { await result.current.refreshMessages() })
    await act(async () => { await result.current.refreshMessages() })

    expect(session.mock.calls.length).toBe(sessionFoer + 2)
    expect(list.mock.calls.length).toBeLessThanOrEqual(listFoer + 1)
  })
})

// ---------------------------------------------------------------------------
// Sidst-valgte samtale skal overleve en genstart (8/9-2026)
//
// Bjørn: «appen glemmer hvilken session man var på efter genstart og det er
// rimelig træls». Id'et blev SKREVET til localStorage — der var bare aldrig
// nogen der læste det. Det vender samtidig en beslutning fra 17. juni om altid
// at lande på greeting-skærmen.
// ---------------------------------------------------------------------------

describe('gendan sidst-valgte samtale', () => {
  it('åbner den samtale man var på', async () => {
    localStorage.setItem('jarvis-desk:activeSession', 's1')
    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(result.current.activeId).toBe('s1'))
    localStorage.clear()
  })

  it('genopliver IKKE en slettet samtale — og glemmer den', async () => {
    // Ellers ville et dødt id hente 404 ved hver eneste opstart, for evigt.
    localStorage.setItem('jarvis-desk:activeSession', 's-findes-ikke')
    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(result.current.sessions.length).toBe(1))
    expect(result.current.activeId).toBeNull()
    expect(localStorage.getItem('jarvis-desk:activeSession')).toBeNull()
  })

  it('lander på greeting når der intet er gemt', async () => {
    localStorage.clear()
    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(result.current.sessions.length).toBe(1))
    expect(result.current.activeId).toBeNull()
  })
})

describe('den gendannede samtale vælger sin flade', () => {
  it('en kode-session åbner i code-fladen', async () => {
    // Uden det åbnede en kode-session i chat-fladen, og så så det ud som om
    // miljø-panelet var forsvundet (Bjørn 8/9-2026).
    localStorage.setItem('jarvis-desk:activeSession', 's1')
    const set = vi.fn()
    const w = ({ children }: { children: ReactNode }) => (
      <SessionProvider config={cfg} onRestore={set}>{children}</SessionProvider>
    )
    renderHook(() => useSessions(), { wrapper: w })
    await waitFor(() => expect(set).toHaveBeenCalled())
    // listSessions-mocken har ingen workspace_kind → chat.
    expect(set).toHaveBeenCalledWith('chat')
    localStorage.clear()
  })
})

describe('en fejlet hentning maa ikke ligne en tom samtale', () => {
  // Codex' punkt 2 (21/9-2026). `select()` havde `.then().finally()` og INGEN
  // `.catch`: faldt hentningen, ryddede den foerst beskederne og satte saa
  // bare loading=false. Resultatet paa skaermen var en samtale uden en eneste
  // besked — ikke til at skelne fra en ny. Det er den mest foruroligende
  // maade en chat kan fejle paa, for den ser ud som om historikken er VAEK.
  // `select()` skriver selv til localStorage, saa tidligere tests i filen
  // efterlader en gemt samtale her. Uden denne blev min mockRejectedValueOnce
  // brugt op af gendannelsen ved mount, foer testen naaede at kalde noget.
  beforeEach(() => localStorage.clear())

  it('siger at beskederne ikke blev hentet — og henter dem paa ny ved forsoeg nummer to', async () => {
    vi.mocked(getSession)
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce({
        session: { id: 's1', title: 'T', updated_at: 'x' },
        messages: [userMsg('u-1', 'hej igen')],
      } as never)
    const { result } = renderHook(() => useSessions(), { wrapper })
    // Vent til listen er inde: gendannelses-effekten fyrer foerst DA, og den
    // maa vaere faerdig foer vi vaelger — ellers vaelger den selv bagefter.
    await waitFor(() => expect(result.current.sessions).toHaveLength(1))
    await act(async () => { result.current.select('s1') })
    await waitFor(() => expect(result.current.loadFejl).toMatch(/kunne ikke hentes/))
    expect(result.current.loading).toBe(false)

    // Og «Proev igen» maa ikke ramme «allerede loaded»-genvejen.
    await act(async () => { result.current.genindlaes() })
    await waitFor(() => expect(result.current.messages).toHaveLength(1))
    expect(result.current.loadFejl).toBe('')
  })
})

// ── RUN-ID SOM PRÆCIS NØGLE (Bjørn 6/10-2026) ──────────────────────────────
//
// «Jeg ser 2 runs i tråden med samme svar.» Dubletten stod IKKE i databasen —
// ligheden mellem svarparrene i vinduet var 1-12 %. Det var bro-kopien der blev
// stående, fordi afdubleringen var et BYTE-match på en prosa serveren selv har
// skrevet om. Mobilens kommentar navngav forskellen samme dag: serveren
// persisterer alle text-blokke UNDTAGEN den første, mens broen joiner dem alle.
describe('mergeServer: run-id slaar tekst-matchet', () => {
  const bro = (runId: string, tekst: string) => ({
    id: `a-${runId}`,
    role: 'assistant' as const,
    content: [{ type: 'text' as const, text: tekst }],
    created_at: '2026-10-06T17:00:00Z',
    parent_id: null,
    clientStatus: 'server_missing_keep_stream' as const,
  })

  it('dropper broen naar run-id matcher, OGSAA naar teksten er forskellig', () => {
    // Serverens kopi mangler den foerste text-blok (den maalte asymmetri), og
    // turen slutter paa en tool-raekke, saa serverCaughtUp er falsk. Begge de
    // gamle veje fejler her — det er praecis dubletten paa skaermen.
    const server = [
      { id: 'message-1', role: 'assistant' as const,
        content: [{ type: 'text' as const, text: 'ANDEN DEL af svaret' }],
        created_at: '2026-10-06T17:00:01Z', parent_id: null,
        run_id: 'visible-bd1727a4' },
      { id: 'message-2', role: 'tool' as const, content: [],
        created_at: '2026-10-06T17:00:02Z', parent_id: null },
    ]
    const merged = mergeServer([bro('visible-bd1727a4', 'FOERSTE DEL. ANDEN DEL af svaret')], server)
    expect(merged.filter((m) => m.role === 'assistant')).toHaveLength(1)
    expect(merged.find((m) => m.id === 'a-visible-bd1727a4')).toBeUndefined()
  })

  it('BEHOLDER broen naar run-id ligger paa et ANDET run', () => {
    const server = [
      { id: 'message-1', role: 'assistant' as const,
        content: [{ type: 'text' as const, text: 'et helt andet svar' }],
        created_at: '2026-10-06T17:00:01Z', parent_id: null,
        run_id: 'visible-et-andet-run' },
      { id: 'message-2', role: 'tool' as const, content: [],
        created_at: '2026-10-06T17:00:02Z', parent_id: null },
    ]
    const merged = mergeServer([bro('visible-bd1727a4', 'mit svar')], server)
    expect(merged.find((m) => m.id === 'a-visible-bd1727a4')).toBeDefined()
  })

  it('BEHOLDER broen naar serveren ikke sender run_id (tomt kort efter genstart)', () => {
    // Fallbacken skal bevares: uden den var dubletten blevet PERMANENT netop
    // i det tilfaelde hvor kortet er tomt.
    const server = [
      { id: 'message-1', role: 'assistant' as const,
        content: [{ type: 'text' as const, text: 'ANDEN DEL af svaret' }],
        created_at: '2026-10-06T17:00:01Z', parent_id: null },
      { id: 'message-2', role: 'tool' as const, content: [],
        created_at: '2026-10-06T17:00:02Z', parent_id: null },
    ]
    const merged = mergeServer([bro('visible-bd1727a4', 'FOERSTE DEL. ANDEN DEL af svaret')], server)
    expect(merged.find((m) => m.id === 'a-visible-bd1727a4')).toBeDefined()
  })

  it('et tomt run_id paa serveren matcher ALDRIG en bro', () => {
    const server = [
      { id: 'message-1', role: 'assistant' as const,
        content: [{ type: 'text' as const, text: 'andet' }],
        created_at: '2026-10-06T17:00:01Z', parent_id: null, run_id: '' },
      { id: 'message-2', role: 'tool' as const, content: [],
        created_at: '2026-10-06T17:00:02Z', parent_id: null },
    ]
    // broen har et id der IKKE starter med 'a-' -> intet run at matche paa
    const uden = { ...bro('x', 'mit svar'), id: 'noget-andet' }
    const merged = mergeServer([uden], server)
    expect(merged.find((m) => m.id === 'noget-andet')).toBeDefined()
  })

  // ── 29/10-2026: "" betyder «uvist», og tekst-matchet skal bære beslutningen ──
  //
  // `besked_run_kobling.run_for()` siger eksplicit at "" betyder «uvist» —
  // ALDRIG «et andet run» — og at klienten derfor skal falde tilbage på sit
  // tekst-match. Men matchet var et BYTE-match (`assistantNorm`), og serveren
  // omskriver blokkene ved persistering (`_with_thinking_block`,
  // `_med_udgivne_filer`, `_normaliser_tekstblokke`). Faldt både run-id og
  // byte-match bort, stod broen VED SIDEN AF serverens kopi: to svar på
  // skærmen. Testen her pinner at faldbacken bruger samme suffix-tolerance som
  // `transcriptFilter` allerede gør — så "" + omskrevet tekst ikke længere er
  // et blindt punkt.
  it('dropper broen naar run_id er tomt OG persisteringen omskrev teksten', () => {
    const svar =
      'Det endelige svar staar her og er langt nok til at taelle som et rigtigt svar. ' +
      'Det fortsaetter over flere linjer, praecis som svarene i den virkelige flade, ' +
      'og slutter med en saetning der kun findes i dette ene svar.'
    // Serverens kopi mangler den FOERSTE text-blok — den maalte asymmetri.
    // Derfor er `assistantNorm` forskellig, selv om det er SAMME svar.
    const server = [
      { id: 'message-1', role: 'assistant' as const,
        content: [{ type: 'text' as const, text: svar }],
        created_at: '2026-10-29T14:00:01Z', parent_id: null, run_id: '' },
      // Turen slutter paa en tool-raekke -> serverCaughtUp er falsk.
      { id: 'message-2', role: 'tool' as const, content: [],
        created_at: '2026-10-29T14:00:02Z', parent_id: null },
    ]
    const merged = mergeServer([bro('visible-29okt', `Foerste afsnit af arbejdsteksten. ${svar}`)], server)
    expect(merged.filter((m) => m.role === 'assistant')).toHaveLength(1)
    expect(merged.find((m) => m.id === 'a-visible-29okt')).toBeUndefined()
  })

  it('beholder broen naar run_id er tomt og teksten er et HELT andet svar', () => {
    // Den anden side af samme regel: uden tekst-match er broen et distinkt
    // svar og maa ikke skjules — ellers forsvinder svaret fra skaermen.
    const server = [
      { id: 'message-1', role: 'assistant' as const,
        content: [{ type: 'text' as const, text: 'Et helt andet svar om noget ganske andet, som ikke deler afslutning med broen overhovedet.' }],
        created_at: '2026-10-29T14:00:01Z', parent_id: null, run_id: '' },
      { id: 'message-2', role: 'tool' as const, content: [],
        created_at: '2026-10-29T14:00:02Z', parent_id: null },
    ]
    const merged = mergeServer([bro('visible-29okt-b', 'Svaret paa det spoergsmaal jeg selv stillede, med sin helt egen afslutning paa sagen.')], server)
    expect(merged.find((m) => m.id === 'a-visible-29okt-b')).toBeDefined()
  })
})

// ---------------------------------------------------------------------------
// 403 paa en fremmed samtale maa ikke blive et evigt poll-loop (8/10-2026)
// ---------------------------------------------------------------------------
describe('403 paa en fremmed samtale', () => {
  // Maalt 8/10-2026: Michelle aabnede en samtale der ikke var hendes, og
  // klienten hentede den igen ~50 gange i traek. `refreshMessages` kaldes af
  // begge views' poll-loop hvert 1,5 sekund, og `refreshActiveSession` havde
  // INGEN catch — hver runde gav en ubehandlet rejection og et nyt 403-kald.
  //
  // Et 403 er et ENDELIGT svar. Klienten skal spoerge én gang, vise den aegte
  // besked, og holde op.
  beforeEach(() => localStorage.clear())

  const fremmed403 = () => Object.assign(new Error('HTTP 403'), {
    category: 'auth', retryable: false, statusCode: 403,
  })

  it('spoerger KUN én gang — pollingen holder op efter afvisningen', async () => {
    const { getSession } = await import('../lib/api')
    const session = vi.mocked(getSession)
    session.mockClear()
    session.mockRejectedValue(fremmed403())

    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(result.current.sessions).toHaveLength(1))
    await act(async () => { result.current.select('s1') })
    await waitFor(() => expect(result.current.loadFejl).toMatch(/ikke adgang/))

    const efterSelect = session.mock.calls.length
    // Ti poll-runder — som views' 1,5-sekunders loop ville kalde dem.
    for (let i = 0; i < 10; i += 1) {
      await act(async () => { await result.current.refreshMessages() })
    }

    // Ingen af de ti runder maa have spoergt igen.
    expect(session.mock.calls.length).toBe(efterSelect)
  })

  it('et nyt VALG af samtalen proever igen — afvisningen laaser ikke for evigt', async () => {
    const { getSession } = await import('../lib/api')
    const session = vi.mocked(getSession)
    session.mockClear()
    session.mockRejectedValueOnce(fremmed403())
      .mockResolvedValue({
        session: { id: 's1', title: 'T', updated_at: 'x' },
        messages: [userMsg('u-1', 'nu virker det')],
      } as never)

    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(result.current.sessions).toHaveLength(1))
    await act(async () => { result.current.select('s1') })
    await waitFor(() => expect(result.current.loadFejl).toMatch(/ikke adgang/))

    // Brugeren vaelger samtalen igen — det er et nyt forsoeg.
    await act(async () => { result.current.select('s1') })
    await waitFor(() => expect(result.current.messages).toHaveLength(1))
  })

  it('en netvaerksfejl laaser IKKE — naeste poll forsoeger igen', async () => {
    // Modstykket: kun 403 er endeligt. En forbigaaende fejl skal ikke
    // efterlade samtalen permanent tom.
    const { getSession } = await import('../lib/api')
    const session = vi.mocked(getSession)
    session.mockClear()
    session.mockRejectedValueOnce(Object.assign(new Error('offline'), {
      category: 'network', retryable: true, statusCode: null,
    }))
      .mockResolvedValue({
        session: { id: 's1', title: 'T', updated_at: 'x' },
        messages: [userMsg('u-1', 'kom tilbage')],
      } as never)

    const { result } = renderHook(() => useSessions(), { wrapper })
    await waitFor(() => expect(result.current.sessions).toHaveLength(1))
    await act(async () => { result.current.select('s1') })
    await act(async () => { await result.current.refreshMessages() })

    await waitFor(() => expect(result.current.messages).toHaveLength(1))
  })
})

it('discards an old in-flight history refresh after switching sessions', async () => {
  localStorage.clear()
  const session = vi.mocked(getSession)
  session.mockReset().mockResolvedValue({ session: { id: 's1', title: 'T', updated_at: 'x' }, messages: [] } as never)
  const { result, unmount } = renderHook(() => useSessions(), { wrapper })
  await act(async () => { result.current.select('s1') })
  let finish!: (value: never) => void
  session.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  let pending!: Promise<void>
  act(() => { pending = result.current.refreshMessages() })
  await act(async () => { result.current.select('s2') })
  await act(async () => {
    finish({ session: { id: 's1' }, messages: [asstMsg('old', 'private')] } as never)
    await pending
  })
  expect(result.current.activeId).toBe('s2')
  expect(result.current.messages.some(m => m.id === 'old')).toBe(false)
  unmount()
})

it('discards an old in-flight history refresh after credential change', async () => {
  localStorage.clear()
  const session = vi.mocked(getSession)
  session.mockReset().mockResolvedValue({ session: { id: 's1', title: 'T', updated_at: 'x' }, messages: [] } as never)
  let token = 'first'  // noqa: literal-credential
  const wrap = ({ children }: { children: ReactNode }) => <SessionProvider config={{ apiBaseUrl: 'http://t', authToken: token }}>{children}</SessionProvider>
  const { result, rerender, unmount } = renderHook(() => useSessions(), { wrapper: wrap })
  await act(async () => { result.current.select('s1') })
  let finish!: (value: never) => void
  session.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  let pending!: Promise<void>
  act(() => { pending = result.current.refreshMessages() })
  token = 'second'  // noqa: literal-credential
  rerender()
  await act(async () => {
    finish({ session: { id: 's1' }, messages: [asstMsg('old', 'private')] } as never)
    await pending
  })
  expect(result.current.messages.some(m => m.id === 'old')).toBe(false)
  unmount()
})

it('clears loaded history and rejects a pending select on credential change', async () => {
  localStorage.clear()
  const session = vi.mocked(getSession)
  session.mockReset().mockResolvedValueOnce({ session: { id: 's1' }, messages: [asstMsg('first', 'private')] } as never)
  let finish!: (value: never) => void
  session.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  let token = 'first'  // noqa: literal-credential
  const wrap = ({ children }: { children: ReactNode }) => <SessionProvider config={{ apiBaseUrl: 'http://t', authToken: token }}>{children}</SessionProvider>
  const { result, rerender, unmount } = renderHook(() => useSessions(), { wrapper: wrap })
  await act(async () => { result.current.select('s1') })
  expect(result.current.messages.some(m => m.id === 'first')).toBe(true)
  act(() => result.current.select('s2'))
  token = 'second'  // noqa: literal-credential
  rerender()
  await act(async () => { finish({ session: { id: 's2' }, messages: [asstMsg('old', 'private')] } as never) })
  expect(result.current.messages.some(m => m.id === 'old' || m.id === 'first')).toBe(false)
  unmount()
})

it('discards a pending select after choosing another session', async () => {
  localStorage.clear()
  const session = vi.mocked(getSession)
  session.mockReset()
  let finish!: (value: never) => void
  session.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
  session.mockResolvedValue({ session: { id: 's2' }, messages: [asstMsg('new', 'new')] } as never)
  const { result, unmount } = renderHook(() => useSessions(), { wrapper })
  act(() => result.current.select('s1'))
  await act(async () => { result.current.select('s2') })
  await act(async () => { finish({ session: { id: 's1' }, messages: [asstMsg('old', 'private')] } as never) })
  expect(result.current.activeId).toBe('s2')
  expect(result.current.messages.some(m => m.id === 'old')).toBe(false)
  unmount()
})

describe('åbn et link til en samtale i dens egen visning', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('jarvis-desk:activeSession', 's1')
    vi.clearAllMocks()
  })
  afterEach(() => localStorage.clear())
  const mountLink = () => {
    const restored = vi.fn()
    const hook = renderHook(() => useSessions(), { wrapper: ({ children }: { children: ReactNode }) => (
      <SessionProvider config={cfg} initialSessionId="linked" onRestore={restored}>{children}</SessionProvider>
    ) })
    return { ...hook, restored }
  }

  it('vælger den linkede kode-samtale frem for en tidligere chat', async () => {
    const { listSessions } = await import('../lib/api')
    vi.mocked(listSessions).mockResolvedValueOnce([
      { id: 's1', kind: 'chat', title: 'T', updated_at: 'x' },
      { id: 'linked', kind: 'code', title: 'C', updated_at: 'x' },
    ])
    const { result, restored } = mountLink()
    await waitFor(() => expect(result.current.activeId).toBe('linked'))
    expect(restored.mock.calls).toEqual([['code']])
    expect(vi.mocked(getSession).mock.calls.map(call => call[1])).toEqual(['linked'])
  })

  it('lader serveren afklare et eksplicit link, selv ved en tom liste', async () => {
    const { listSessions } = await import('../lib/api')
    vi.mocked(listSessions).mockResolvedValueOnce([])
    const { result, restored } = mountLink()
    await waitFor(() => expect(result.current.activeId).toBe('linked'))
    expect(restored).not.toHaveBeenCalled()
  })

  it('bevarer linket ved en fejl i sidepanelet', async () => {
    const { listSessions } = await import('../lib/api')
    vi.mocked(listSessions).mockRejectedValueOnce(new Error('offline'))
    const { result } = mountLink()
    await waitFor(() => expect(result.current.activeId).toBe('linked'))
    expect(vi.mocked(getSession).mock.calls.map(call => call[1])).toEqual(['linked'])
  })

  it('overskriver ikke en ny samtale med et forsinket link', async () => {
    const { listSessions } = await import('../lib/api')
    let finish!: (value: Awaited<ReturnType<typeof listSessions>>) => void
    vi.mocked(listSessions).mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
    const { result, restored } = mountLink()
    act(() => { result.current.newChat() })
    await act(async () => { finish([{ id: 'linked', kind: 'code', title: 'C', updated_at: 'x' }]) })
    expect(result.current.activeId).toBeNull()
    expect(getSession).not.toHaveBeenCalled()
    expect(restored).not.toHaveBeenCalled()
  })

  it('respekterer et manuelt valg mens listen hentes', async () => {
    const { listSessions } = await import('../lib/api')
    let finish!: (value: Awaited<ReturnType<typeof listSessions>>) => void
    vi.mocked(listSessions).mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
    const { result, restored } = mountLink()
    await act(async () => { result.current.select('manual') })
    await act(async () => { finish([{ id: 'linked', kind: 'code', title: 'C', updated_at: 'x' }]) })
    expect(result.current.activeId).toBe('manual')
    expect(restored).not.toHaveBeenCalled()
  })
})
