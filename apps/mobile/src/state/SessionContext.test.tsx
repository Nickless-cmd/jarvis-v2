jest.mock('expo-secure-store', () => { const data = new Map<string, string>(); return { getItemAsync: async (key: string) => data.get(key) ?? null, setItemAsync: async (key: string, value: string) => { data.set(key, value) } } })
import { act, render, renderHook, waitFor } from '@testing-library/react-native'
import { Text } from 'react-native'
import { SessionProvider, mergeServer, useSessions } from './SessionContext'
import type { ChatMessage } from '../lib/types'

const mockListSessions = jest.fn()
const mockCreateSession = jest.fn()
const mockGetSession = jest.fn()
const mockGetRoutineUpdates = jest.fn()

jest.mock('../lib/apiClient', () => ({
  listSessions: (config: unknown) => mockListSessions(config),
  createSession: (config: unknown) => mockCreateSession(config),
  getSession: (...args: unknown[]) => mockGetSession(...args),
  getRoutineUpdates: (config: unknown, sessionId: string) => mockGetRoutineUpdates(config, sessionId)
}))

const config = {
  apiBaseUrl: 'https://api.srvlab.dk/',
  authToken: 'token'
}

function Probe() {
  const { sessions, activeId, messages, loading, refresh, select, create, appendLocalMessage, replaceMessages } =
    useSessions()

  return (
    <>
      <Text>{loading ? 'loading' : 'ready'}</Text>
      <Text>{sessions.map((session) => session.id).join(',') || 'none'}</Text>
      <Text>{activeId ?? 'inactive'}</Text>
      <Text>{messages.map((message) => message.id).join(',') || 'empty'}</Text>
      <Text onPress={() => void refresh(config)}>refresh</Text>
      <Text onPress={() => void select(config, 's2')}>select</Text>
      <Text
        onPress={async () => {
          await create(config)
        }}
      >
        create
      </Text>
      <Text
        onPress={() =>
          appendLocalMessage({
            id: 'local',
            role: 'user',
            content: 'Hej',
            created_at: 'now'
          })
        }
      >
        append
      </Text>
      <Text
        onPress={() =>
          appendLocalMessage({
            id: 'local-assistant-run1-1',
            role: 'assistant',
            content: 'Streamet svar',
            content_json: [{ type: 'text', text: 'Før arbejdet' }, { type: 'text', text: 'Endeligt svar' }],
            created_at: 'now'
          })
        }
      >
        appendAssistant
      </Text>
      <Text onPress={() => appendLocalMessage({
        id: 'local-assistant-replay', role: 'assistant', content: 'Andet snapshot', created_at: 'now',
      })}>appendOtherAssistant</Text>
      <Text
        onPress={() =>
          replaceMessages([
            {
              id: 'replaced',
              role: 'assistant',
              content: 'Svar',
              created_at: 'now'
            }
          ])
        }
      >
        replace
      </Text>
    </>
  )
}

beforeEach(() => {
  mockListSessions.mockReset()
  mockCreateSession.mockReset()
  mockGetSession.mockReset()
  mockGetRoutineUpdates.mockReset()
})

it('refreshes, selects, creates, and updates local messages', async () => {
  mockListSessions.mockResolvedValue([{ id: 's1', title: 'One', updated_at: 'now' }])
  mockGetSession.mockResolvedValue({
    session: { id: 's2', title: 'Two', updated_at: 'now' },
    messages: [{ id: 'm1', role: 'assistant', content: 'Hej', created_at: 'now' }]
  })
  mockCreateSession.mockResolvedValue({ id: 's3', title: 'Three', updated_at: 'now' })

  const screen = await render(
    <SessionProvider>
      <Probe />
    </SessionProvider>
  )

  expect(screen.getByText('ready')).toBeTruthy()
  expect(screen.getByText('none')).toBeTruthy()
  expect(screen.getByText('inactive')).toBeTruthy()
  expect(screen.getByText('empty')).toBeTruthy()

  await act(async () => {
    await screen.getByText('refresh').props.onPress()
  })

  await waitFor(() => expect(screen.getByText('s1')).toBeTruthy())

  await act(async () => {
    await screen.getByText('select').props.onPress()
  })

  await waitFor(() => expect(screen.getByText('s2')).toBeTruthy())
  await waitFor(() => expect(screen.getByText('m1')).toBeTruthy())

  await act(async () => {
    await screen.getByText('create').props.onPress()
  })

  await waitFor(() => expect(screen.getByText('s3,s1')).toBeTruthy())
  await waitFor(() => expect(screen.getByText('empty')).toBeTruthy())

  await act(async () => {
    await screen.getByText('append').props.onPress()
  })

  await waitFor(() => expect(screen.getByText('local')).toBeTruthy())

  await act(async () => {
    await screen.getByText('replace').props.onPress()
  })

  await waitFor(() => expect(screen.getByText('replaced')).toBeTruthy())
})

it('clears sessions, active id, and messages after provider remount', async () => {
  mockCreateSession.mockResolvedValue({ id: 's3', title: 'Three', updated_at: 'now' })

  const screen = await render(
    <SessionProvider>
      <Probe />
    </SessionProvider>
  )

  await act(async () => {
    await screen.getByText('create').props.onPress()
  })

  await waitFor(() => expect(screen.getAllByText('s3')).toHaveLength(2))
  await waitFor(() => expect(screen.getByText('empty')).toBeTruthy())

  await act(async () => {
    await screen.getByText('append').props.onPress()
  })

  await waitFor(() => expect(screen.getByText('local')).toBeTruthy())

  await act(async () => {
    screen.unmount()
  })

  const remounted = await render(
    <SessionProvider>
      <Probe />
    </SessionProvider>
  )

  await waitFor(() => expect(remounted.getByText('none')).toBeTruthy())
  expect(remounted.getByText('inactive')).toBeTruthy()
  expect(remounted.getByText('empty')).toBeTruthy()
})

it('tilføjer ikke et replay-snapshot efter serverens endelige svar allerede er hentet', async () => {
  const serverMessages = [
    { id: 'u1', role: 'user', content: 'Godkend prop', created_at: 'now' },
    { id: 'a1', role: 'assistant', content: 'Status. Endeligt svar',
      content_json: [{ type: 'text', text: 'Status' }, { type: 'text', text: 'Endeligt svar' }], created_at: 'now' },
  ]
  mockGetSession.mockResolvedValue({
    session: { id: 's2', title: 'Two', updated_at: 'now' }, messages: serverMessages,
  })
  const screen = await render(<SessionProvider><Probe /></SessionProvider>)
  await act(async () => { await screen.getByText('select').props.onPress() })
  await act(async () => { screen.getByText('appendAssistant').props.onPress() })
  expect(screen.getByText('u1,a1')).toBeTruthy()
})

it('304 fletter lokale snapshots igen selv om serverens array er uændret', async () => {
  const serverMessages = [
    { id: 'u1', role: 'user', content: 'Godkend prop', created_at: 'now' },
    { id: 'a1', role: 'assistant', content: 'Endeligt svar', created_at: 'now' },
  ]
  mockGetSession.mockResolvedValue({
    session: { id: 's2', title: 'Two', updated_at: 'now' }, messages: serverMessages,
    uaendret: true,
  })
  const screen = await render(<SessionProvider><Probe /></SessionProvider>)
  await act(async () => { await screen.getByText('select').props.onPress() })
  await act(async () => { screen.getByText('appendOtherAssistant').props.onPress() })
  expect(screen.getByText('u1,a1,local-assistant-replay')).toBeTruthy()
  await act(async () => { await screen.getByText('select').props.onPress() })
  expect(screen.getByText('u1,a1')).toBeTruthy()
})

// G1 (spec §10): porteret fra desk's bevist-virkende mergeServer-bro. Disse
// tests spejler desk's SessionContext.test.tsx-suite (mobil-content er en streng).
const userMsg = (id: string, text: string): ChatMessage => ({
  id,
  role: 'user',
  content: text,
  created_at: 'now'
})
const asstMsg = (id: string, text: string): ChatMessage => ({
  id,
  role: 'assistant',
  content: text,
  created_at: 'now'
})
const toolMsg = (id: string): ChatMessage => ({
  id,
  role: 'tool',
  content: 'tool-resultat',
  created_at: 'now'
})

describe('mergeServer afdublering', () => {
  it('dropper optimistisk bruger-besked når serveren har indhentet svaret', () => {
    const local = [{ ...userMsg('u-123', 'hej'), clientStatus: 'optimistic_user' as const }]
    const server = [userMsg('srv-u', 'hej'), asstMsg('srv-a', 'svar')]
    const merged = mergeServer(local, server)
    expect(merged.filter((m) => m.role === 'user').length).toBe(1)
  })

  it('afdublerer på indhold mens svaret stadig streamer (server har bruger-besked, intet svar)', () => {
    const local = [{ ...userMsg('u-9', 'spørgsmål'), clientStatus: 'optimistic_user' as const }]
    const server = [userMsg('srv-u', 'spørgsmål')]
    const merged = mergeServer(local, server)
    expect(merged.filter((m) => m.role === 'user').length).toBe(1)
  })

  it('beholder optimistisk besked som bro når serveren slet ikke har den endnu', () => {
    const local = [{ ...userMsg('u-7', 'ny'), clientStatus: 'optimistic_user' as const }]
    const merged = mergeServer(local, [])
    expect(merged.some((m) => m.id === 'u-7')).toBe(true)
  })

  it('BEVARER streamet svar mens en tool-runde stadig kører (transcript slutter på tool)', () => {
    const local = [
      { ...asstMsg('a-final', 'det endelige svar'), clientStatus: 'server_missing_keep_stream' as const }
    ]
    const server = [
      userMsg('srv-u', 'spm'),
      asstMsg('srv-a-mid', 'lad mig tjekke'),
      toolMsg('srv-t1'),
      toolMsg('srv-t2')
    ]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'a-final')).toBe(true)
  })

  it('dropper broen når turen ER færdig (transcript slutter på den persisterede assistant)', () => {
    const local = [
      { ...asstMsg('a-final', 'svar'), clientStatus: 'server_missing_keep_stream' as const }
    ]
    const server = [userMsg('srv-u', 'spm'), toolMsg('srv-t1'), asstMsg('srv-a', 'svar')]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'a-final')).toBe(false)
    expect(merged.filter((m) => m.role === 'assistant').length).toBe(1)
  })

  // REGRESSION (Bjørn 2026-06-29, "3 svar lander samtidig"; porteret fra desk):
  // bro + serverens persisterede kopi af SAMME run kollapser til ÉT — også med tool-hale.
  it('RUN-DEDUP: bro + serverens persisterede kopi af samme run kollapser til ÉT (selv med tool-hale)', () => {
    const local = [
      { ...asstMsg('a-run1', 'her er svaret'), clientStatus: 'server_missing_keep_stream' as const }
    ]
    const server = [userMsg('srv-u', 'spm'), asstMsg('srv-a', 'her er svaret'), toolMsg('srv-t1'), toolMsg('srv-t2')]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'a-run1')).toBe(false)
    expect(merged.filter((m) => m.role === 'assistant' && m.content === 'her er svaret').length).toBe(1)
  })

  it('RUN-DEDUP: distinkt endeligt svar bevares når serveren kun har mellem-rundens tekst', () => {
    const local = [
      { ...asstMsg('a-final', 'det endelige svar'), clientStatus: 'server_missing_keep_stream' as const }
    ]
    const server = [userMsg('srv-u', 'spm'), asstMsg('srv-mid', 'lad mig tjekke'), toolMsg('srv-t1')]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'a-final')).toBe(true)
  })

  it('RUN-DEDUP: normaliserer whitespace så rå bro matcher serverens rensede kopi', () => {
    const local = [
      { ...asstMsg('a-ws', 'linje  et\n\nlinje to'), clientStatus: 'server_missing_keep_stream' as const }
    ]
    const server = [userMsg('srv-u', 'spm'), asstMsg('srv-a', 'linje et linje to'), toolMsg('srv-t1')]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'a-ws')).toBe(false)
  })

  // MÅLT 6/10-2026 (Bjørn: «mobil klienten viser 2 beskeder i chatview når du
  // svarer»). Broen bærer HELE turen — `blocksToAssistantText` joiner alle
  // text-blokke fra den levende stream. Serveren persisterer derimod alle
  // text-blokke UNDTAGEN den første (målt på message-48f9616a og
  // message-e46058df: content == join(blok 1..slut)). Derfor er de to tekster
  // ALDRIG ens, `serverAsstTexts.has(assistantNorm(lm))` fejler, og da
  // transcriptet slutter på en tool-række (81.750 tool-rækker i DB'en;
  // nyeste session slutter på `tool`) er serverCaughtUp=false → broen blev
  // holdt VED SIDEN AF serverens kopi → slutteksten stod to gange.
  it('DUBLET: broens sluttekst findes i serverens tekst selv når teksterne ikke er ens', () => {
    const foerste = 'Jeg går til sagen: de to forslag skal godkendes og verificeres.'
    const anden = 'De to forslag i køen er mine egne: bruger-scope i db_fts.py og db_runtime_misc.py.'
    const slut = 'Begge ting er fikset, pushet og bevist.'
    const local = [{
      id: 'local-assistant-run1',
      role: 'assistant' as const,
      // Broens content = HELE turen (alle blokke, inkl. den første).
      content: `${foerste} ${anden} ${slut}`,
      content_json: [
        { type: 'text', text: foerste },
        { type: 'text', text: anden },
        { type: 'text', text: slut }
      ],
      created_at: 'now',
      clientStatus: 'server_missing_keep_stream' as const
    }]
    // Serveren har persisteret ALT undtagen den første blok — og slutter på tool.
    const server = [
      userMsg('srv-u', 'spm'),
      asstMsg('srv-a', `${anden} ${slut}`),
      toolMsg('srv-t1')
    ]
    const merged = mergeServer(local, server)
    expect(merged.filter((m) => m.role === 'assistant').length).toBe(1)
    expect(merged.some((m) => m.id === 'local-assistant-run1')).toBe(false)
  })

  it('DUBLET-VÆRN: distinkt sluttekst bevares når serveren kun har mellemteksten', () => {
    // Samme form som ovenfor, men serveren mangler det ENDELIGE svar. Broen
    // SKAL bevares — ellers forsvinder svaret (Bjørn 23/6-regressionen).
    const mellem = 'Lad mig tjekke koden først.'
    const slut = 'Det endelige svar står her, og det er ikke persisteret endnu.'
    const local = [{
      id: 'local-assistant-run2',
      role: 'assistant' as const,
      content: `${mellem} ${slut}`,
      content_json: [
        { type: 'text', text: mellem },
        { type: 'text', text: slut }
      ],
      created_at: 'now',
      clientStatus: 'server_missing_keep_stream' as const
    }]
    const server = [
      userMsg('srv-u', 'spm'),
      asstMsg('srv-a', mellem),
      toolMsg('srv-t1')
    ]
    const merged = mergeServer(local, server)
    expect(merged.some((m) => m.id === 'local-assistant-run2')).toBe(true)
  })
})

it('select() bevarer local-assistant-snapshot når serveren endnu ikke har indhentet (G1)', async () => {
  // Regression for G1: en resync/poll-select midt i svar-halen wholesale-
  // replacede før beskeder → svaret forsvandt. Nu flettes: snapshottet bevares
  // indtil serverens transcript slutter på den persisterede assistant.
  mockGetSession.mockResolvedValue({
    session: { id: 's2', title: 'Two', updated_at: 'now' },
    // Server har endnu KUN bruger-beskeden + en tool-runde (intet endeligt svar)
    messages: [
      { id: 'srv-u', role: 'user', content: 'spm', created_at: 'now' },
      { id: 'srv-t', role: 'tool', content: 'tool', created_at: 'now' }
    ]
  })

  const screen = await render(
    <SessionProvider>
      <Probe />
    </SessionProvider>
  )

  // Simulér et lokalt-streamet assistant-snapshot (persistAssistantSnapshot).
  await act(async () => {
    screen.getByText('appendAssistant').props.onPress()
  })
  await waitFor(() => expect(screen.getByText(/local-assistant/)).toBeTruthy())

  // En resync-select lander mens serveren endnu ikke har persisteret svaret.
  await act(async () => {
    await screen.getByText('select').props.onPress()
  })

  // Snapshottet må IKKE være wiped — broen overlever (serveren har ikke indhentet).
  await waitFor(() => expect(screen.getByText(/local-assistant/)).toBeTruthy())
})

/** 19/9-2026: ved 304 flettes serverlisten ikke igen — men KUN hvis det er den
 *  liste vi sidst flettede. Er den lokale liste skiftet (ny samtale), og vender
 *  man tilbage til en uændret session, skal beskederne komme igen. */
it('et 304 efter en ny samtale bringer den gamle samtales beskeder tilbage', async () => {
  const beskeder = [{ id: 'g1', role: 'user', content: 'gammel', created_at: 'now' }]
  const session = { id: 's2', title: 'T', updated_at: 'now', messages: beskeder }
  mockGetSession.mockResolvedValueOnce({ session, messages: beskeder, uaendret: false })
  mockCreateSession.mockResolvedValueOnce({ id: 'ny', title: 'Ny', updated_at: 'now' })
  mockGetSession.mockResolvedValueOnce({ session, messages: beskeder, uaendret: true })

  const screen = await render(<SessionProvider><Probe /></SessionProvider>)
  await act(async () => { await screen.getByText('select').props.onPress() })
  await waitFor(() => expect(screen.getByText('g1')).toBeTruthy())

  await act(async () => { await screen.getByText('create').props.onPress() })
  await waitFor(() => expect(screen.getByText('empty')).toBeTruthy())

  await act(async () => { await screen.getByText('select').props.onPress() })
  await waitFor(() => expect(screen.getByText('g1')).toBeTruthy())
})

// ── RUN-ID SOM PRÆCIS NØGLE (Bjørn 6/10-2026) ──────────────────────────────
//
// De tre tekst-regler er heuristikker paa en prosa serveren selv skriver om, og
// hver ny false-positive har krævet en ny regel. Serveren sender nu `run_id`
// med, og det kan ikke brækkes af en omskrivning.
describe('mergeServer: run-id slaar tekst-heuristikkerne', () => {
  // PRODUKTIONENS FORMAT, ikke et opdigtet. `StreamContext` bygger
  // `local-assistant-<runId>-<timestamp>` — desk bygger `a-<runId>`. Foerste
  // udgave af rettelsen var en kopi af desks `startsWith('a-')` og var derfor
  // DOED KODE paa mobilen; en test der pinnede mit eget format havde bekraeftet
  // den.
  const bro = (runId: string, tekst: string) => ({
    id: `local-assistant-${runId}-1791312000000`,
    role: 'assistant' as const,
    content: tekst,
    created_at: 'now',
    clientStatus: 'server_missing_keep_stream' as const,
  })

  it('dropper broen naar run-id matcher, OGSAA naar teksten er forskellig', () => {
    const server = [
      { ...asstMsg('srv-a', 'kort'), run_id: 'visible-bd1727a4' },
      toolMsg('srv-t'),
    ]
    const merged = mergeServer(
      [bro('visible-bd1727a4', 'et helt andet og meget laengere svar end serverens')],
      server)
    expect(merged.filter((m) => m.role === 'assistant').length).toBe(1)
    expect(merged.find((m) => m.id.startsWith('local-assistant-'))).toBeUndefined()
  })

  it('run-id med bindestreger i sig parses korrekt', () => {
    const server = [
      { ...asstMsg('srv-a', 'kort'), run_id: 'visible-bd1727a4-631641feb6dd' },
      toolMsg('srv-t'),
    ]
    const merged = mergeServer(
      [bro('visible-bd1727a4-631641feb6dd', 'noget helt andet og langt nok til at undgaa delvis match')],
      server)
    expect(merged.find((m) => m.id.startsWith('local-assistant-'))).toBeUndefined()
  })

  it('BEHOLDER broen naar serveren ikke sender run_id', () => {
    const server = [asstMsg('srv-a', 'kort'), toolMsg('srv-t')]
    const merged = mergeServer(
      [bro('visible-bd1727a4', 'et helt andet og meget laengere svar end serverens')],
      server)
    expect(merged.find((m) => m.id.startsWith('local-assistant-'))).toBeDefined()
  })

  it('BEHOLDER broen naar run_id ligger paa et ANDET run', () => {
    const server = [
      { ...asstMsg('srv-a', 'kort'), run_id: 'visible-et-andet-run' },
      toolMsg('srv-t'),
    ]
    const merged = mergeServer(
      [bro('visible-bd1727a4', 'et helt andet og meget laengere svar end serverens')],
      server)
    expect(merged.find((m) => m.id.startsWith('local-assistant-'))).toBeDefined()
  })
})

it('loads a routine through the scoped endpoint before showing any history', async () => {
  mockGetRoutineUpdates.mockResolvedValue({ mode: 'scoped', messages: [{ id: 'm', role: 'assistant', content: 'safe', created_at: 'now' }] })
  function RoutineProbe() {
    const { select, messages } = useSessions()
    return <><Text onPress={() => void select(config, 'routine-1')}>openRoutine</Text><Text>{messages.map((m) => m.content).join(',')}</Text></>
  }
  const screen = await render(<SessionProvider><RoutineProbe /></SessionProvider>)
  await act(async () => { await screen.getByText('openRoutine').props.onPress() })
  await waitFor(() => expect(screen.getByText('safe')).toBeTruthy())
  expect(mockGetRoutineUpdates).toHaveBeenCalledWith(config, 'routine-1')
  expect(mockGetSession).not.toHaveBeenCalled()
})

it('uses only the server-owned legacy response when the pilot is off', async () => {
  const oldConfig = { ...config, apiBaseUrl: 'https://old-server.example' }
  mockGetRoutineUpdates.mockResolvedValue({ mode: 'legacy', messages: [] })
  mockGetSession.mockResolvedValue({ session: { id: 'routine-1', title: 'Routine', updated_at: 'now' }, messages: [] })
  function RoutineProbe() {
    const { select } = useSessions()
    return <Text onPress={() => void select(oldConfig, 'routine-1')}>openRoutine</Text>
  }
  const screen = await render(<SessionProvider><RoutineProbe /></SessionProvider>)
  await act(async () => { await screen.getByText('openRoutine').props.onPress() })
  expect(mockGetSession).not.toHaveBeenCalled()
  expect(mockGetRoutineUpdates).toHaveBeenCalledWith(oldConfig, 'routine-1')
})

it('never falls back to legacy history when scoped routine access is denied', async () => {
  mockGetRoutineUpdates.mockRejectedValue({ statusCode: 403 })
  function RoutineProbe() {
    const { select } = useSessions()
    return <Text onPress={() => select(config, 'routine-1').catch(() => undefined)}>openRoutine</Text>
  }
  const screen = await render(<SessionProvider><RoutineProbe /></SessionProvider>)
  await act(async () => { await screen.getByText('openRoutine').props.onPress() })
  expect(mockGetRoutineUpdates).toHaveBeenCalled()
  expect(mockGetSession).not.toHaveBeenCalled()
})

it('discards a delayed result after a newer account selects a session', async () => {
  let finish!: (value: unknown) => void
  mockGetRoutineUpdates.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
  mockGetRoutineUpdates.mockResolvedValueOnce({ mode: 'scoped', messages: [{ id: 'new', role: 'assistant', content: 'new-account', created_at: 'now' }] })
  function RoutineProbe() {
    const { select, messages } = useSessions()
    return <><Text onPress={() => void select(config, 'routine-1').catch(() => undefined)}>old</Text><Text onPress={() => void select({ ...config, authToken: 'new-token' }, 'routine-2')}>new</Text><Text>{messages.map((m) => m.content).join(',')}</Text></>
  }
  const screen = await render(<SessionProvider><RoutineProbe /></SessionProvider>)
  await act(async () => { screen.getByText('old').props.onPress() })
  await act(async () => { screen.getByText('new').props.onPress() })
  await waitFor(() => expect(screen.getByText('new-account')).toBeTruthy())
  await act(async () => { finish({ mode: 'scoped', messages: [{ id: 'old', role: 'assistant', content: 'old-account', created_at: 'now' }] }) })
  expect(screen.queryByText('old-account')).toBeNull()
})

it('clears previously loaded routine content when a later initial fetch is denied', async () => {
  mockGetRoutineUpdates.mockResolvedValueOnce({ mode: 'scoped', messages: [{ id: 'm', role: 'assistant', content: 'private', created_at: 'now' }] })
    .mockRejectedValueOnce({ statusCode: 403 })
  function RoutineProbe() {
    const { select, messages, activeId } = useSessions()
    return <><Text onPress={() => select(config, 'routine-1').catch(() => undefined)}>openRoutine</Text><Text>{activeId || 'none'}</Text><Text>{messages.map((m) => m.content).join(',') || 'empty'}</Text></>
  }
  const screen = await render(<SessionProvider><RoutineProbe /></SessionProvider>)
  await act(async () => { await screen.getByText('openRoutine').props.onPress() })
  expect(screen.getByText('private')).toBeTruthy()
  await act(async () => { await screen.getByText('openRoutine').props.onPress() })
  expect(screen.queryByText('private')).toBeNull()
  expect(screen.getByText('empty')).toBeTruthy()
})

it('keeps in-flight local messages when scoped routine history is refreshed', async () => {
  mockGetRoutineUpdates.mockResolvedValue({ mode: 'scoped', messages: [{ id: 'm', role: 'assistant', content: 'server', created_at: 'now' }] })
  function RoutineProbe() {
    const { select, messages, appendLocalMessage } = useSessions()
    return <><Text onPress={() => void select(config, 'routine-1')}>openRoutine</Text><Text onPress={() => appendLocalMessage({ id: 'local', role: 'user', content: 'pending', created_at: 'now' })}>appendPending</Text><Text>{messages.map((m) => m.content).join(',')}</Text></>
  }
  const screen = await render(<SessionProvider><RoutineProbe /></SessionProvider>)
  await act(async () => { screen.getByText('openRoutine').props.onPress() })
  await act(async () => { screen.getByText('appendPending').props.onPress() })
  await act(async () => { screen.getByText('openRoutine').props.onPress() })
  await waitFor(() => expect(screen.getByText('server,pending')).toBeTruthy())
})

it('never downgrades to legacy history after the scoped endpoint was observed', async () => {
  const scopedConfig = { ...config, apiBaseUrl: 'https://previously-scoped.test' }
  mockGetRoutineUpdates.mockResolvedValueOnce({ mode: 'scoped', messages: [] }).mockResolvedValueOnce({ mode: 'legacy', messages: [] })
  function RoutineProbe() {
    const { select } = useSessions()
    return <Text onPress={() => select(scopedConfig, 'routine-1').catch(() => undefined)}>openRoutine</Text>
  }
  const first = await render(<SessionProvider><RoutineProbe /></SessionProvider>)
  await act(async () => { await first.getByText('openRoutine').props.onPress() })
  await first.unmount()
  const second = await render(<SessionProvider><RoutineProbe /></SessionProvider>)
  await act(async () => { await second.getByText('openRoutine').props.onPress() })
  expect(mockGetRoutineUpdates).toHaveBeenCalledTimes(2)
  expect(mockGetSession).not.toHaveBeenCalled()
})

it('shows a safe compatibility error for an old server without scoped capability', async () => {
  mockGetRoutineUpdates.mockRejectedValue({ statusCode: 404 })
  function RoutineProbe() {
    const { select, sessionLoadError } = useSessions()
    return <><Text onPress={() => select({ ...config, apiBaseUrl: 'https://old-404.test' }, 'routine-1').catch(() => undefined)}>openRoutine</Text><Text>{sessionLoadError}</Text></>
  }
  const screen = await render(<SessionProvider><RoutineProbe /></SessionProvider>)
  await act(async () => { await screen.getByText('openRoutine').props.onPress() })
  expect(screen.getByText('Rutinesamtalen kan ikke indlæses sikkert. Opdater serveren, eller prøv igen senere.')).toBeTruthy()
  expect(mockGetSession).not.toHaveBeenCalled()
})

it('flytter aldrig en lokal svarhale fra en åben samtale til den næste', async () => {
  mockCreateSession.mockResolvedValue({ id: 's1', title: 'One', updated_at: 'now' })
  mockGetSession.mockResolvedValue({
    session: { id: 's2', title: 'Two', updated_at: 'now' },
    messages: [{ id: 'new-question', role: 'user', content: 'Ny', created_at: 'now' }],
  })
  const screen = await render(<SessionProvider><Probe /></SessionProvider>)
  await act(async () => { await screen.getByText('create').props.onPress() })
  await act(async () => { screen.getByText('appendAssistant').props.onPress() })
  expect(screen.getByText(/local-assistant/)).toBeTruthy()
  await act(async () => { screen.getByText('select').props.onPress() })
  await waitFor(() => expect(screen.getByText('new-question')).toBeTruthy())
  expect(screen.queryByText(/local-assistant/)).toBeNull()
})

it('Desk 404 fjerner både transcript og binding. Netudfald bevarer dem.', async () => {
  const { result } = await renderHook(useSessions, { wrapper: SessionProvider })
  mockGetSession.mockResolvedValueOnce({
    session: { id: 'desk', kind: 'code', workspace_kind: 'workstation', workspace_root: '/repo' },
    messages: [{ id: 'm', role: 'user', content: 'Hej' }],
  })
  await act(async () => { await result.current.select(config, 'desk') })
  mockGetSession.mockRejectedValueOnce(new Error('offline'))
  await act(async () => { await result.current.select(config, 'desk', true).catch(() => undefined) })
  expect(result.current.activeSession?.workspace_root).toBe('/repo')
  expect(result.current.messages).toHaveLength(1)
  mockGetSession.mockRejectedValueOnce({ statusCode: 404 })
  await act(async () => { await result.current.select(config, 'desk', true).catch(() => undefined) })
  expect(result.current.activeId).toBeNull()
  expect(result.current.activeSession).toBeNull()
  expect(result.current.messages).toEqual([])
  expect(result.current.sessionLoadError).toBeTruthy()
  await expect(result.current.select(config, 'desk', true)).rejects.toThrow('superseded')
})

it('et sent svar fra Code eller Desk-listen kan ikke overskrive det sidste tryk på Chat', async () => {
  const { result } = await renderHook(useSessions, { wrapper: SessionProvider })
  let finish!: (v: unknown) => void, finishList!: (v: unknown) => void
  mockGetSession.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  mockListSessions.mockReturnValueOnce(new Promise(resolve => { finishList = resolve }))
  const desk = { id: 'desk', kind: 'code' }
  const chat = { id: 'chat', kind: 'chat' }
  mockGetSession.mockResolvedValueOnce({ session: chat, messages: [{ id: 'latest' }] })
  await act(async () => {
    const slow = result.current.select(config, 'desk', false, 'code')
    const list = result.current.refresh(config, 'code', true)
    result.current.newChat(true)
    await result.current.select(config, 'chat', false, 'chat')
    finish({ session: desk, messages: [{ id: 'old' }] })
    finishList([desk])
    await expect(slow).rejects.toThrow('superseded')
    await list
  })
  expect(result.current.sessions).toEqual([chat])
  expect(result.current.activeId).toBe('chat')
  expect(result.current.messages.map(row => row.id)).toEqual(['latest'])
  expect(result.current.loading).toBe(false)
})

it.each([{ kind: 'chat' }, { kind: 'code', archived: true }])('afviser en gemt Code-genvej med forkert flade eller arkivstatus %j', async flags => {
  const { result } = await renderHook(useSessions, { wrapper: SessionProvider })
  mockGetSession.mockResolvedValueOnce({ session: { id: 'old', ...flags }, messages: [{ id: 'm' }] })
  await act(async () => {
    await expect(result.current.select(config, 'old', false, 'code')).rejects.toThrow()
  })
  expect(result.current.activeId).toBeNull()
  expect(result.current.messages).toEqual([])
})

it('henter først et Code-vindue og bevarer ældre beskeder under efterfølgende Desk-opdateringer', async () => {
  const { result } = await renderHook(useSessions, { wrapper: SessionProvider })
  const session = { id: 'desk', kind: 'code' }
  const full = { session, messages: [{ id: 'first' }, { id: 'last' }] }
  mockGetSession.mockResolvedValueOnce({ session: { ...session, history_truncated: true }, messages: [{ id: 'last' }] })
  await act(async () => { await result.current.select(config, 'desk', false, 'code') })
  expect(mockGetSession).toHaveBeenLastCalledWith(config, 'desk', true)
  expect(result.current.activeSession?.history_truncated).toBe(true)
  let finish!: (v: unknown) => void
  mockGetSession.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  await act(async () => {
    const loading = result.current.select(config, 'desk', true, 'code', true)
    await expect(result.current.select(config, 'desk', true)).rejects.toThrow('superseded')
    finish(full)
    await loading
  })
  expect(mockGetSession).toHaveBeenLastCalledWith(config, 'desk', false)
  expect(result.current.messages).toHaveLength(2)
  mockGetSession.mockResolvedValueOnce(full)
  await act(async () => { await result.current.select(config, 'desk', true) })
  expect(mockGetSession).toHaveBeenLastCalledWith(config, 'desk', false)
  await act(async () => { result.current.newChat(true) })
  mockGetSession.mockResolvedValueOnce(full)
  await act(async () => { await result.current.select(config, 'desk') })
  expect(mockGetSession).toHaveBeenLastCalledWith(config, 'desk', true)
})
