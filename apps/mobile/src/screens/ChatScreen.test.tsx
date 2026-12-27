import { fireEvent, render, waitFor, act } from '@testing-library/react-native'
import { ChatScreen } from './ChatScreen'
import type { StreamErrorInfo } from '../state/StreamContext'

const config = {
  apiBaseUrl: 'https://api.srvlab.dk/',
  authToken: 'token'
}

const mockRefresh = jest.fn().mockResolvedValue(undefined)
const mockCreate = jest.fn()
const mockSend = jest.fn()
const mockStop = jest.fn()
const mockApprove = jest.fn()
const mockDeny = jest.fn()

type MockStream = {
  state: {
    status: 'idle' | 'working' | 'interrupted' | 'hung' | 'error' | 'done'
    blocks: []
    activeRunId?: string
  }
  approval: null | {
    approvalId: string
    tool: string
    message: string
    detail?: string
    sessionId?: string
  }
  streamError: null | StreamErrorInfo
  clearError: () => void
  approve: typeof mockApprove
  deny: typeof mockDeny
  send: typeof mockSend
  stop: typeof mockStop
  /** Opsamling af et ventende kort på tværs af samtaler (20/9-2026). */
  opsamlVentende: () => Promise<void>
  follow: () => void
  stopFollow: () => void
  forladSession?: (sid: string | null) => void
}

/**
 * Strømmens token-tal. Den ÆGTE tilstand bærer det ALTID
 * (`initialStreamState`), så mocken skal også — ellers måler testene en
 * tilstand der ikke findes.
 */
const mockBrug = { input: 0, output: 0, cacheHit: 0, cacheMiss: 0 }

let mockSidst: MockStream | null = null
let mockBeriget: MockStream | null = null

/**
 * Mocken udfylder det den ægte tilstand altid bærer.
 *
 * Testene bygger deres `state` i hånden — 16 steder med kun `status` og
 * `blocks` — så uden dette ville hver ny læsning af et felt vælte hele
 * suiten (som `usage` gjorde 30/9-2026). Objektet huskes pr. `mockStream`, så
 * identiteten er stabil mellem renders: en frisk reference hver gang ville
 * kunne sætte en effekt med `stream.state` i afhængighederne i ring.
 */
const mockMedBrug = (): MockStream => {
  if (mockSidst !== mockStream) {
    mockSidst = mockStream
    mockBeriget = { ...mockStream, state: { usage: mockBrug, ...mockStream.state } } as MockStream
  }
  return mockBeriget as MockStream
}

let mockSessions = {
  activeId: 'session-1',
  messages: [
    {
      id: 'user-1',
      role: 'user' as const,
      content: 'Hej Jarvis',
      created_at: '2026-06-17T00:00:00.000Z'
    }
  ],
  refresh: mockRefresh,
  create: mockCreate
}

let mockStream: MockStream = {
  state: {
    status: 'error',
    blocks: []
  },
  approval: null,
  streamError: null,
  clearError: jest.fn(),
  approve: mockApprove,
  deny: mockDeny,
  send: mockSend,
  stop: mockStop,
  opsamlVentende: jest.fn(async () => {}),
  follow: jest.fn(),
  stopFollow: jest.fn()
}

jest.mock('../state/AuthContext', () => ({
  useAuth: () => ({ config })
}))

jest.mock('../state/SessionContext', () => ({
  useSessions: () => mockSessions
}))

jest.mock('../state/StreamContext', () => ({
  useStream: () => mockMedBrug()
}))

jest.mock('../components/Composer', () => ({
  Composer: (props: {
    onSend: (text: string) => void
    permission?: string
    onPressPermission?: () => void
  }) => {
    const ReactLib = jest.requireActual('react')
    const { Text } = jest.requireActual('react-native')
    return ReactLib.createElement(
      ReactLib.Fragment,
      null,
      ReactLib.createElement(Text, null, `Composer permission ${props.permission ?? 'none'}`),
      // Mocken skal foelge den AEGTE kontrakt: ingen handler = ingen knap.
      // Uden det kan en test ikke se forskel paa «skjult» og «vist», og saa
      // maaler den kun sig selv.
      props.onPressPermission
        ? ReactLib.createElement(Text, { onPress: props.onPressPermission }, 'Open permissions')
        : null,
      ReactLib.createElement(Text, { onPress: () => props.onSend('ret remote delen') }, 'Send mocked composer')
    )
  }
}))

jest.mock('../components/PermissionPicker', () => ({
  PermissionPicker: (props: {
    open: boolean
    onSelect: (mode: 'ask' | 'trust') => void
  }) => {
    const ReactLib = jest.requireActual('react')
    const { Text } = jest.requireActual('react-native')
    return props.open
      ? ReactLib.createElement(Text, { onPress: () => props.onSelect('trust') }, 'Choose full access')
      : null
  }
}))

jest.mock('../components/LiveSamtale', () => ({
  LiveSamtale: () => null
}))

jest.mock('../components/MessageList', () => ({
  MessageList: ({ bottomInset }: { bottomInset: number }) => {
    const ReactLib = jest.requireActual('react')
    const { Text } = jest.requireActual('react-native')
    return ReactLib.createElement(Text, { accessibilityHint: String(bottomInset) }, 'Messages')
  }
}))

jest.mock('react-native-safe-area-context', () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 })
}))

jest.mock('../components/SidePanel', () => ({
  SidePanel: () => null
}))

jest.mock('../lib/useConnectivity', () => ({
  useConnectivity: () => 'connected'
}))

// HVIDLISTE, ikke en delvis mock: alt der ikke staar her er `undefined` naar
// skaermen kalder det. En ny eksport i apiClient braekker derfor denne fil
// uden at have noget med den at goere - det er praecis hvad der skete da
// kontekst-ringen kom til.
jest.mock('../lib/apiClient', () => ({
  // Enheds-reglen (19/9-2026): «ved ikke» — code mode låses ikke i testene.
  hentKodeAdgang: jest.fn().mockResolvedValue(null),
  // Genoptagelses-varslet: standarden er «ingenting at fortaelle», saa de
  // oevrige tests ikke faar et banner de ikke har bedt om. Det skal staa her
  // — mocken er en HVIDLISTE, og uden linjen kaster skaermen paa et kald der
  // ikke findes.
  hentGenoptagelsesVarsel: jest.fn().mockResolvedValue(null),
  whoami: jest.fn().mockResolvedValue({ user_id: 'u', display_name: 'Bjørn', role: 'owner' }),
  getModelOptions: jest.fn().mockResolvedValue([]),
  getContextUsage: jest.fn().mockResolvedValue(null),
  compactNow: jest.fn().mockResolvedValue({ started: true }),
  steerRun: jest.fn().mockResolvedValue(undefined),
  getGitStatus: jest.fn().mockResolvedValue(null),
  hentNotifikationer: jest.fn().mockResolvedValue({ poster: [], antal: 0 }),
  afgoerNotifikation: jest.fn().mockResolvedValue({ ok: true, fejl: '' })
}))

beforeEach(() => {
  jest.clearAllMocks()
  mockSessions = {
    activeId: 'session-1',
    messages: [
      {
        id: 'user-1',
        role: 'user',
        content: 'Hej Jarvis',
        created_at: '2026-06-17T00:00:00.000Z'
      }
    ],
    refresh: mockRefresh,
    create: mockCreate
  }
  mockStream = {
    state: {
      status: 'error',
      blocks: []
    },
    approval: null,
    streamError: null,
    clearError: jest.fn(),
    approve: mockApprove,
    deny: mockDeny,
    send: mockSend,
    stop: mockStop,
    opsamlVentende: jest.fn(async () => {}),
    follow: jest.fn(),
    stopFollow: jest.fn(),
    forladSession: jest.fn()
  }
})

it('shows retry after a failed stream and resends the last user message', async () => {
  const screen = await render(<ChatScreen />)

  await waitFor(() => expect(screen.getByText('Prøv igen')).toBeTruthy())
  await fireEvent.press(screen.getByText('Prøv igen'))

  expect(mockCreate).not.toHaveBeenCalled()
  // 4. arg (model-opts) ignoreres her — testen handler om retry-routing.
  expect(mockSend.mock.calls[0].slice(0, 3)).toEqual([config, 'session-1', 'Hej Jarvis'])
})

it('hides retry while the stream is working', async () => {
  mockStream = {
    ...mockStream,
    state: {
      status: 'working',
      blocks: []
    }
  }

  const screen = await render(<ChatScreen />)

  expect(screen.queryByText('Prøv igen')).toBeNull()
})

it('renders approval requests and forwards explicit decisions', async () => {
  mockStream = {
    ...mockStream,
    state: {
      status: 'working',
      blocks: []
    },
    approval: {
      approvalId: 'approval-1',
      tool: 'shell',
      message: 'Tillad kommando?'
    }
  }

  const screen = await render(<ChatScreen />)

  await waitFor(() => expect(screen.getByText('Tillad kommando?')).toBeTruthy())
  await fireEvent.press(screen.getByText('Tillad'))
  await fireEvent.press(screen.getByText('Afvis'))

  expect(mockApprove).toHaveBeenCalledWith(config)
  expect(mockDeny).toHaveBeenCalledWith(config)
})

// ── Session-gate paa tool-godkendelseskortet (22/12-2026) ──────────────────
//
// `opsamlVentende` samler ejerens ventende kort paa tvaers af samtaler, saa
// det staar klar naar han skifter samtale. Men en tool-godkendelse fra én
// samtale maa IKKE tegnes i en anden samtale.
it('skjuler et godkendelseskort der tilhoerer en ANDEN samtale', async () => {
  mockStream = {
    ...mockStream,
    state: { status: 'idle', blocks: [] },
    approval: {
      approvalId: 'approval-fremmed',
      tool: 'shell',
      message: 'Tillad i anden samtale?',
      sessionId: 'session-2'
    }
  }

  const screen = await render(<ChatScreen />)
  expect(screen.queryByText('Tillad i anden samtale?')).toBeNull()
})

it('viser et godkendelseskort der tilhoerer den AABNE samtale', async () => {
  mockStream = {
    ...mockStream,
    state: { status: 'idle', blocks: [] },
    approval: {
      approvalId: 'approval-egen',
      tool: 'shell',
      message: 'Tillad i denne samtale?',
      sessionId: 'session-1'
    }
  }

  const screen = await render(<ChatScreen />)
  await waitFor(() => expect(screen.getByText('Tillad i denne samtale?')).toBeTruthy())
})

it('viser et ubesvaret pause_and_ask over skrivefeltet og sender valget', async () => {
  mockSessions.messages.push({
    id: 'ask-1', role: 'assistant', content: '', created_at: '2026-10-09T00:00:00.000Z',
    content_json: [{ type: 'tool_use', name: 'pause_and_ask', result: JSON.stringify({
      kind: 'pause_and_ask', question: 'Hvilke flader?', options: ['Desk', 'Mobil'],
    }) }],
  } as never)

  const screen = await render(<ChatScreen />)
  expect(screen.getByText('Hvilke flader?')).toBeTruthy()
  await fireEvent.press(screen.getByText('Desk'))
  await fireEvent.press(screen.getByText('Send svar'))
  expect(mockSend.mock.calls[0].slice(0, 3)).toEqual([config, 'session-1', 'Desk'])
})

it('sender svaret ind i det VENTENDE run i stedet for i køen', async () => {
  // Målt 16/10-2026 på Bjørns telefon: kortet stod, knappen sagde «Sender…»,
  // og der skete ingenting.
  //
  // Årsagen: et run der venter på et pause_and_ask-svar ER `working`. Gik
  // svaret gennem `ensureSessionAndSend`, blev det lagt i followup-køen — og
  // den tømmes først når `busy` falder, men runnet venter netop på dét svar.
  // Deadlock.
  //
  // Testen ovenfor kunne ikke se fejlen: dens stream-status er `error`, altså
  // ikke-busy. Virkelighedens tilstand er `working` med et aktivt run.
  const api = require('../lib/apiClient')
  mockSessions.messages.push({
    id: 'ask-1', role: 'assistant', content: '', created_at: '2026-10-09T00:00:00.000Z',
    content_json: [{ type: 'tool_use', name: 'pause_and_ask', result: JSON.stringify({
      kind: 'pause_and_ask', question: 'Hvilke flader?', options: ['Desk', 'Mobil'],
    }) }],
  } as never)
  mockStream = { ...mockStream, state: { status: 'working', blocks: [], activeRunId: 'run-1' } }

  const screen = await render(<ChatScreen />)
  expect(screen.getByText('Hvilke flader?')).toBeTruthy()
  await fireEvent.press(screen.getByText('Desk'))
  await fireEvent.press(screen.getByText('Send svar'))

  await waitFor(() => expect(api.steerRun).toHaveBeenCalledWith(config, 'run-1', 'Desk'))
  // Ingen kø-chip: svaret blev leveret, ikke lagt til side.
  expect(screen.queryByTestId('koe-chip')).toBeNull()
  expect(mockSend).not.toHaveBeenCalled()
})

it('tilladelses-knappen findes IKKE i chat-fladen', async () => {
  // Tilladelser handler om hvad Jarvis maa goere ved filer og skal. I en
  // samtale er skjoldet et ikon man aldrig roerer, paa den plads hvor de faa
  // knapper man BRUGER skal staa.
  const screen = await render(<ChatScreen />)
  await waitFor(() => expect(screen.getByText('Send mocked composer')).toBeTruthy())
  expect(screen.queryByText('Open permissions')).toBeNull()
})

it('sender permission-valget og bruger samtalens værktøjs-mode', async () => {
  mockStream = {
    ...mockStream,
    state: {
      status: 'idle',
      blocks: []
    }
  }

  // I CODE-fladen: det er dér knappen bor nu.
  const screen = await render(<ChatScreen kodeTilstand />)

  await waitFor(() => expect(screen.getByText('Composer permission ask')).toBeTruthy())
  fireEvent.press(screen.getByText('Open permissions'))
  fireEvent.press(await screen.findByText('Choose full access'))
  await waitFor(() => expect(screen.getByText('Composer permission trust')).toBeTruthy())
  fireEvent.press(screen.getByText('Send mocked composer'))

  expect(mockSend).toHaveBeenCalledWith(
    config,
    'session-1',
    'ret remote delen',
    // KODE-FLADEN SENDER CODE (24/9-2026). Før stod der 'chat' her — og
    // testen pinnede dermed fejlen som om den var kontrakten: samtalen var
    // kind='code' i databasen, men hver besked gik som chat, så broen afviste
    // skærmbilledet og hele computer-use-gruppen.
    expect.objectContaining({ mode: 'code', approvalMode: 'trust' })
  )
})

it('en besked i CHAT-fladen sendes som chat', async () => {
  // Modstykket til kode-fladen: uden den ville «altid code» også bestå.
  mockStream = { ...mockStream, state: { status: 'idle', blocks: [] } }
  const screen = await render(<ChatScreen />)
  await waitFor(() => expect(screen.getByText('Send mocked composer')).toBeTruthy())
  fireEvent.press(screen.getByText('Send mocked composer'))
  expect(mockSend).toHaveBeenCalledWith(
    config,
    'session-1',
    'ret remote delen',
    expect.objectContaining({ mode: 'chat' })
  )
})

it('UDEN en tidligere session vises greeting-siden, ikke en tom traad', async () => {
  // Bjoern bad om «greeting side lige som i desk» naar der ingen session er.
  // Den virkede allerede, men INGEN test roerte den - saa det var en paastand
  // uden belaeg.
  mockSessions = { ...mockSessions, activeId: '', messages: [] }
  const screen = await render(<ChatScreen />)
  await waitFor(() => expect(screen.getByTestId('greeting-hero')).toBeTruthy())
})

it('MED beskeder er greeting VAEK', async () => {
  // Den maa ikke ligge og skygge for traaden.
  const screen = await render(<ChatScreen />)
  await waitFor(() => expect(screen.queryByTestId('greeting-hero')).toBeNull())
})

// ─────────────────────────────────────────────────────────────────────────
// LEDNINGEN, ikke enhederne (16/9-2026). Fixet fra 12/9 var testet med
// detach og genoptag kaldt direkte op ad hinanden — ikke gennem AppState-
// handleren. Her: et run koerer, appen gaar i baggrunden og kommer tilbage.
describe('retur fra baggrund mens et run koerer', () => {
  const { AppState } = require('react-native')
  const api = require('../lib/apiClient')

  it('kobler paa igen — samme vej som koldstart', async () => {
    let handler: ((s: string) => void) | undefined
    const spy = jest.spyOn(AppState, 'addEventListener').mockImplementation((_t: unknown, h: unknown) => {
      handler = h as (s: string) => void
      return { remove: jest.fn() }
    })
    AppState.currentState = 'active'
    const originalSnapshot = api.getActiveRunSnapshot
    api.getActiveRunSnapshot = jest.fn().mockResolvedValue([{ sessionId: 'session-1', runId: 'run-1' }])
    const follow = jest.fn()
    mockSessions = { ...mockSessions, select: jest.fn().mockResolvedValue(undefined) } as never
    const genoptagKoerende = jest.fn().mockReturnValue(false)
    mockStream = { ...mockStream, state: { status: 'working', blocks: [] }, follow, detachForBackground: jest.fn(), genoptagKoerende } as never

    await render(<ChatScreen />)
    // Koldstart: foerste tick ser ledig → travl.
    await waitFor(() => expect(follow).toHaveBeenCalledTimes(1))

    await act(async () => { handler?.('background') })
    await act(async () => { handler?.('active') })

    // Intet at genoptage (genoptag gav false) → pollen skal koble paa igen.
    expect(genoptagKoerende).toHaveBeenCalled()
    await waitFor(() => expect(follow.mock.calls.length).toBeGreaterThanOrEqual(2))
    spy.mockRestore()
    api.getActiveRunSnapshot = originalSnapshot
  })
})

it('følger næste run når Løkken skifter run-id uden ledig poll imellem', async () => {
  const { AppState } = require('react-native')
  const spy = jest.spyOn(AppState, 'addEventListener').mockImplementation(() => ({ remove: jest.fn() }))
  const oldAppState = AppState.currentState
  AppState.currentState = 'active'
  const api = require('../lib/apiClient')
  const originalSnapshot = api.getActiveRunSnapshot
  let runId = 'run-1'
  api.getActiveRunSnapshot = jest.fn(async () => [{ sessionId: 'session-1', runId, status: 'working' }])
  const follow = jest.fn()
  mockStream = { ...mockStream, state: { status: 'working', blocks: [], activeRunId: 'old-run' }, follow } as never
  try {
    await render(<ChatScreen />)
    await waitFor(() => expect(follow).toHaveBeenCalledTimes(1))
    runId = 'run-2'
    await waitFor(() => expect(follow).toHaveBeenCalledTimes(2), { timeout: 10000 })
  } finally {
    api.getActiveRunSnapshot = originalSnapshot
    AppState.currentState = oldAppState
    spy.mockRestore()
  }
}, 12000)


it('samtaleskift beder stroemmen slippe den forrige samtale', async () => {
  const { AppState } = require('react-native')
  const spy = jest.spyOn(AppState, 'addEventListener').mockImplementation(() => ({ remove: jest.fn() }))
  const forladSession = jest.fn()
  mockStream = { ...mockStream, forladSession } as never
  mockSessions = { ...mockSessions, select: jest.fn().mockResolvedValue(undefined) } as never
  const screen = await render(<ChatScreen />)
  await waitFor(() => expect(forladSession).toHaveBeenCalledWith('session-1'))
  mockSessions = { ...mockSessions, activeId: 'session-2' } as never
  await screen.rerender(<ChatScreen />)
  await waitFor(() => expect(forladSession).toHaveBeenLastCalledWith('session-2'))
  spy.mockRestore()
})

// Claude Desktop §6 (19/9-2026): en besked skrevet mens han svarer lægges i
// kø og sendes bagefter — og at fjerne den afbryder ALDRIG turen.
describe('køen', () => {
  // Som testene ovenfor: i jest giver AppState.addEventListener intet
  // abonnement tilbage, og rerender kører effektens oprydning.
  let spy: jest.SpyInstance
  beforeEach(() => {
    const { AppState } = require('react-native')
    spy = jest.spyOn(AppState, 'addEventListener').mockImplementation(() => ({ remove: jest.fn() }))
  })
  afterEach(() => spy.mockRestore())

  it('under et svar sendes intet — beskeden står i kø og går afsted bagefter', async () => {
    mockStream = { ...mockStream, state: { status: 'working', blocks: [] } }
    const screen = await render(<ChatScreen />)
    await act(async () => { fireEvent.press(screen.getByText('Send mocked composer')) })
    expect(mockSend).not.toHaveBeenCalled()
    expect(screen.getByTestId('koe-chip')).toBeTruthy()
    expect(screen.getByText('ret remote delen')).toBeTruthy()

    mockStream = { ...mockStream, state: { status: 'done', blocks: [] } }
    await screen.rerender(<ChatScreen />)
    await waitFor(() => expect(mockSend).toHaveBeenCalled())
    expect(mockSend.mock.calls[0][2]).toBe('ret remote delen')
    expect(screen.queryByTestId('koe-chip')).toBeNull()
  })

  it('at fjerne den fra køen hverken sender den eller stopper svaret', async () => {
    mockStream = { ...mockStream, state: { status: 'working', blocks: [] } }
    const screen = await render(<ChatScreen />)
    await act(async () => { fireEvent.press(screen.getByText('Send mocked composer')) })
    await act(async () => { fireEvent.press(screen.getByLabelText('Fjern fra kø')) })
    expect(screen.queryByTestId('koe-chip')).toBeNull()
    expect(mockStop).not.toHaveBeenCalled()
    mockStream = { ...mockStream, state: { status: 'done', blocks: [] } }
    await screen.rerender(<ChatScreen />)
    expect(mockSend).not.toHaveBeenCalled()
  })

  it('send nu styrer det aktive run og starter ikke et parallelt run', async () => {
    const api = require('../lib/apiClient')
    mockStream = { ...mockStream, state: { status: 'working', blocks: [], activeRunId: 'run-1' } }
    const screen = await render(<ChatScreen />)
    await act(async () => { fireEvent.press(screen.getByText('Send mocked composer')) })
    await act(async () => { fireEvent.press(screen.getByLabelText('Send nu til aktivt run')) })
    await waitFor(() => expect(api.steerRun).toHaveBeenCalledWith(config, 'run-1', 'ret remote delen'))
    expect(mockSend).not.toHaveBeenCalled()
    expect(screen.queryByTestId('koe-chip')).toBeNull()
  })
})

// ── Fladen skal følge med ind i den nye samtale (21/9-2026) ──────────────────
//
// Bjørn: «ny samtale kan ikke skelne mellem om den er i kode mode eller chat
// mode og opretter alle sessioner i chat mode». Rettelsen samlede de tre veje
// bag én dør, og det var rigtigt.
//
// Men vagten der blev sat op om den, matcher på KILDETEKST — regexer mod
// `ChatScreen.tsx`. Efterprøvet: vender man `art` om til
// `kodeTilstand ? 'chat' : 'code'` — altså præcis hans fejl, spejlvendt —
// består alle 38 tests. Vagten kan ikke se den fejl den findes for.
//
// De to her kalder skærmen i stedet for at læse den.
function _appStateSpion() {
  // Uden den her vaelter `return () => sub.remove()` i ChatScreen naar
  // effekten koerer om (dens deps indeholder `sessions.activeId`, som disse
  // tests aendrer). Det er samme spion som «retur fra baggrund» bruger.
  const { AppState } = require('react-native')
  return jest.spyOn(AppState, 'addEventListener')
    .mockImplementation(() => ({ remove: jest.fn() }) as never)
}

it('en ny samtale i KODE-fladen oprettes som code', async () => {
  const spion = _appStateSpion()
  mockSessions = { ...mockSessions, activeId: null } as never   // ingen aktiv samtale endnu
  mockStream = { ...mockStream, state: { status: 'idle', blocks: [] } }
  mockCreate.mockResolvedValue({ id: 'ny-1' })

  const screen = await render(<ChatScreen kodeTilstand />)
  fireEvent.press(screen.getByText('Send mocked composer'))

  await waitFor(() => expect(mockCreate).toHaveBeenCalled())
  expect(mockCreate).toHaveBeenCalledWith(config, 'Kode-session', 'code')
  spion.mockRestore()
})

it('en ny samtale i CHAT-fladen oprettes som chat', async () => {
  const spion = _appStateSpion()
  mockSessions = { ...mockSessions, activeId: null } as never   // ingen aktiv samtale endnu
  mockStream = { ...mockStream, state: { status: 'idle', blocks: [] } }
  mockCreate.mockResolvedValue({ id: 'ny-2' })

  const screen = await render(<ChatScreen />)
  fireEvent.press(screen.getByText('Send mocked composer'))

  await waitFor(() => expect(mockCreate).toHaveBeenCalled())
  expect(mockCreate).toHaveBeenCalledWith(config, 'Ny samtale', 'chat')
  spion.mockRestore()
})

// ── Genoptagelses-varslet (28/9-2026) ────────────────────────────────────
//
// Maalt: NUL forekomster af «recovery» i hele mobil-kildekoden, mens andelen
// af koersler der ikke naar «completed» gik fra 2-8 % til 13-21 % (20.-28.
// sep), drevet af `pending-tool-intent`. Paa telefonen stoppede en koersel
// der gik i genoptagelse bare — med den tekst den naaede, og ingen
// forklaring. Det er dét man oplever som et tavst cut.
//
// Banneret blev fjernet i 230 (Bjørn: «Det står allerede i bunden af din
// besked»). Han bad det tilbage i 231 — men OVER KOMPOSEREN, som desk har
// haft det siden 25/9, ikke i toppen af skaermen hvor det skubbede traaden
// ned og gav en haard kant under header'en.
describe('genoptagelses-varslet', () => {
  const hent = require('../lib/apiClient').hentGenoptagelsesVarsel as jest.Mock
  let spy: jest.SpyInstance

  beforeEach(() => {
    // Samme stump som filens egen AppState-describe: den globale
    // `jest.clearAllMocks()` toemmer implementeringen, og uden en abonnent
    // kaster oprydningen paa `sub.remove()`.
    const { AppState } = require('react-native')
    spy = jest.spyOn(AppState, 'addEventListener').mockImplementation(() => ({ remove: jest.fn() }))
    hent.mockReset()
    hent.mockResolvedValue(null)
  })
  afterEach(() => spy.mockRestore())

  it('spoerger serveren naar samtalen aabnes', async () => {
    await render(<ChatScreen />)
    await waitFor(() => expect(hent).toHaveBeenCalledWith(config, 'session-1'))
  })

  it('viser beskeden serveren sender', async () => {
    hent.mockResolvedValue({
      notice: { reason: 'pending-tool-intent', continuing: true,
                message: 'Jarvis havde stadig et vaerktoejskald klar.' },
    })
    const s = await render(<ChatScreen />)
    await waitFor(() => expect(s.getByTestId('genoptagelses-banner')).toBeTruthy())
    expect(s.getByText('Jarvis havde stadig et vaerktoejskald klar.')).toBeTruthy()
  })

  it('ingenting at genoptage — intet banner', async () => {
    const s = await render(<ChatScreen />)
    await waitFor(() => expect(hent).toHaveBeenCalled())
    expect(s.queryByTestId('genoptagelses-banner')).toBeNull()
  })

  // Kan vi ikke spoerge, maa samtalen ikke gaa i staa. Fejlen sluges — men
  // tavst paa SKAERMEN, ikke i koden: der proeves igen naeste gang.
  it('en fejl fra serveren vaelter ikke skaermen', async () => {
    hent.mockRejectedValue(new Error('nede'))
    const s = await render(<ChatScreen />)
    await waitFor(() => expect(hent).toHaveBeenCalled())
    expect(s.queryByTestId('genoptagelses-banner')).toBeNull()
    // Skaermen staar: komponisten er der stadig, saa turen kan fortsaette.
    expect(s.getByText(/Composer permission/)).toBeTruthy()
  })
})

it('holder aktivitetsrækken fri af den målte komponist og tastaturet', async () => {
  const spion = _appStateSpion()
  const { Keyboard } = jest.requireActual('react-native')
  const events: Record<string, (event?: unknown) => void> = {}
  const keys = jest.spyOn(Keyboard, 'addListener').mockImplementation((name: unknown, handler: unknown) => {
    events[String(name)] = handler as (event?: unknown) => void
    return { remove: jest.fn() }
  })
  try {
    mockStream.state.status = 'working'
    const screen = await render(<ChatScreen />)
    const mål = async (height: number) => {
      await fireEvent(screen.getByText('Send mocked composer'), 'layout', { nativeEvent: { layout: { height } } })
    }
    const bund = () => Number(screen.getByText('Messages').props.accessibilityHint)
    await mål(168)
    expect(bund()).toBe(168)
    await act(async () => { events.keyboardDidShow!({ endCoordinates: { height: 310 } }) })
    expect(bund()).toBe(478)
    await mål(92)
    expect(bund()).toBe(402)
    await act(async () => { events.keyboardDidHide!() })
    expect(bund()).toBe(92)
  } finally {
    keys.mockRestore()
    spion.mockRestore()
  }
})
