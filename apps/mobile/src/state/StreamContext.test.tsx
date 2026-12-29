import { act, render, waitFor } from '@testing-library/react-native'
import { Text } from 'react-native'
import { StreamProvider, useStream } from './StreamContext'
import type { StreamHandlers } from '../lib/streamClient'
import type { StreamEvent } from '../lib/sseProtocol'

const mockAppendLocalMessage = jest.fn()
const mockStartStream = jest.fn()
const mockFollowSession = jest.fn()
const mockCancelRun = jest.fn()
const mockApproveTool = jest.fn()
const mockDenyTool = jest.fn()
const mockSelect = jest.fn()
const mockGetActiveRunSnapshot = jest.fn()
const mockHentVentendeGodkendelse = jest.fn()

jest.mock('./SessionContext', () => ({
  useSessions: () => ({
    appendLocalMessage: (message: unknown) => mockAppendLocalMessage(message),
    select: (...args: unknown[]) => mockSelect(...args)
  })
}))

jest.mock('../lib/streamClient', () => ({
  startStream: (...args: unknown[]) => mockStartStream(...args),
  followSession: jest.fn((...args: unknown[]) => mockFollowSession(...args))
}))

jest.mock('../lib/apiClient', () => ({
  approveTool: (...args: unknown[]) => mockApproveTool(...args),
  cancelRun: (...args: unknown[]) => mockCancelRun(...args),
  denyTool: (...args: unknown[]) => mockDenyTool(...args),
  getActiveRunSnapshot: (...args: unknown[]) => mockGetActiveRunSnapshot(...args),
  hentVentendeGodkendelse: (...args: unknown[]) => mockHentVentendeGodkendelse(...args)
}))

const config = {
  apiBaseUrl: 'https://api.srvlab.dk/',
  authToken: 'token'
}

function Probe() {
  const { approval, approve, deny, opsamlVentende, state, send, stop, detachForBackground, restoreResearch, genoptagKoerende, forladSession, ejerSession} = useStream()

  return (
    <>
      <Text>{state.status}</Text>
      <Text>{state.activeRunId ?? 'no-run'}</Text>
      <Text>{approval?.message ?? 'no-approval'}</Text>
      <Text>{`approval-session:${approval?.sessionId ?? 'ingen'}`}</Text>
      <Text onPress={() => void opsamlVentende(config)}>opsaml</Text>
      <Text onPress={() => send(config, 'session-1', 'Hej Jarvis')}>send</Text>
      <Text onPress={() => send(config, 'session-1', 'Hej hurtigt', { thinkingMode: 'fast', approvalMode: 'trust', researchMode: true })}>send-controlled</Text>
      <Text onPress={() => send(config, 'session-1', 'her ser du', { attachmentBlocks: [
        { type: 'image', attachment_id: '6a048f50', filename: 'skærm.png', mime_type: 'image/png' }
      ] })}>send-med-billede</Text>
      <Text onPress={() => void stop(config)}>stop</Text>
      <Text onPress={() => detachForBackground()}>detach</Text>
      <Text onPress={() => { genoptagKoerende(config) }}>genoptag</Text>
      <Text onPress={() => forladSession('session-2')}>forlad</Text>
      <Text onPress={() => forladSession('session-1')}>bliv</Text>
      <Text>{`ejer:${ejerSession ?? 'ingen'}`}</Text>
      <Text onPress={() => restoreResearch({ runId: 'research-1', status: 'researching', tier: 'orchestrated' })}>restore-research</Text>
      <Text>{state.research?.phase ?? 'no-research'}</Text>
      <Text onPress={() => void approve(config)}>approve</Text>
      <Text onPress={() => void deny(config)}>deny</Text>
    </>
  )
}

beforeEach(() => {
  jest.clearAllMocks()
  const { followSession } = jest.requireMock('../lib/streamClient') as { followSession: jest.Mock }
  followSession.mockReset()
  followSession.mockImplementation((...args: unknown[]) => mockFollowSession(...args))
  mockFollowSession.mockReturnValue({ abort: jest.fn(), getRunId: () => 'run-1', getOffset: () => 0 })
  mockStartStream.mockReturnValue({
    abort: jest.fn(),
    getRunId: () => 'run-123',
    getOffset: () => 0
  })
  mockApproveTool.mockResolvedValue(undefined)
  mockDenyTool.mockResolvedValue(undefined)
  mockSelect.mockResolvedValue(undefined)
  mockHentVentendeGodkendelse.mockResolvedValue(null)
  mockGetActiveRunSnapshot.mockResolvedValue([])
})

it('reconcile refreshes transcript and active runs without inventing message_stop', async () => {
  const screen = await render(<StreamProvider><Probe /></StreamProvider>)
  await act(async () => { screen.getByText('send').props.onPress() })
  const handlers = mockStartStream.mock.calls[0][1] as StreamHandlers

  await act(async () => { handlers.onReconcile?.('unknown') })
  await waitFor(() => expect(mockSelect).toHaveBeenCalledWith(config, 'session-1', true))

  expect(mockGetActiveRunSnapshot).toHaveBeenCalledWith(config)
  expect(screen.getByText('done')).toBeTruthy()
  expect(mockAppendLocalMessage).not.toHaveBeenCalledWith(
    expect.objectContaining({ role: 'assistant' })
  )
})

it('reconcile reattaches the live run with GET semantics and saved cursor', async () => {
  const abort = jest.fn()
  mockStartStream.mockReturnValueOnce({
    abort,
    getRunId: () => 'run-old',
    getOffset: () => 6
  }).mockReturnValue({ abort: jest.fn(), getRunId: () => 'run-new', getOffset: () => 6 })
  mockGetActiveRunSnapshot.mockResolvedValue([
    { sessionId: 'session-1', runId: 'run-new', status: 'working' }
  ])
  const screen = await render(<StreamProvider><Probe /></StreamProvider>)
  await act(async () => { screen.getByText('send').props.onPress() })
  const handlers = mockStartStream.mock.calls[0][1] as StreamHandlers

  await act(async () => { handlers.onReconcile?.('pruned') })
  await waitFor(() => expect(mockStartStream).toHaveBeenCalledTimes(2))

  expect(abort).toHaveBeenCalled()
  expect(mockStartStream.mock.calls[1][0]).toMatchObject({
    message: '',
    genoptag: { runId: 'run-new', fromIdx: 6 }
  })
})

it('genbruger en levende follow og prøver igen efter passivt SSE-brud', async () => {
  function FollowProbe() {
    const { follow } = useStream()
    return (
      <>
        <Text onPress={() => follow(config, 'session-1', 'run-1')}>samme-run</Text>
        <Text onPress={() => follow(config, 'session-1', 'run-2')}>nyt-run</Text>
      </>
    )
  }
  const screen = await render(<StreamProvider><FollowProbe /></StreamProvider>)
  await act(async () => { screen.getByText('samme-run').props.onPress() })
  await act(async () => { screen.getByText('samme-run').props.onPress() })
  expect(mockFollowSession).toHaveBeenCalledTimes(1)
  const firstHandlers = mockFollowSession.mock.calls[0][2] as StreamHandlers
  await act(async () => { firstHandlers.onError?.(new Error('socket closed')) })
  await act(async () => { screen.getByText('samme-run').props.onPress() })
  expect(mockFollowSession).toHaveBeenCalledTimes(2)
  await act(async () => { screen.getByText('nyt-run').props.onPress() })
  expect(mockFollowSession).toHaveBeenCalledTimes(3)
})

it('gendanner aktiv research fra cold-start snapshot', async () => {
  const screen = await render(<StreamProvider><Probe /></StreamProvider>)
  await act(async () => { screen.getByText('restore-research').props.onPress() })
  expect(screen.getByText('researching')).toBeTruthy()
})

it('detaches a backgrounded mobile stream without cancelling the server run', async () => {
  const abort = jest.fn()
  mockStartStream.mockReturnValue({
    abort,
    getRunId: () => 'run-123',
    getOffset: () => 0
  })

  const screen = await render(
    <StreamProvider>
      <Probe />
    </StreamProvider>
  )

  await act(async () => {
    screen.getByText('send').props.onPress()
  })
  await act(async () => {
    screen.getByText('detach').props.onPress()
  })

  expect(abort).toHaveBeenCalledTimes(1)
  expect(mockCancelRun).not.toHaveBeenCalled()
  expect(screen.getByText('working')).toBeTruthy()
})

it('videresender per-turn thinking og approval controls', async () => {
  const screen = await render(
    <StreamProvider>
      <Probe />
    </StreamProvider>
  )

  await act(async () => {
    screen.getByText('send-controlled').props.onPress()
  })

  expect(mockStartStream).toHaveBeenCalledWith(
    expect.objectContaining({
      message: 'Hej hurtigt',
      thinkingMode: 'fast',
      approvalMode: 'trust',
      researchMode: true
    }),
    expect.any(Object)
  )
})

it('appends a local message and updates state from stream events', async () => {
  let handlers: StreamHandlers | undefined
  mockStartStream.mockImplementation((_request: unknown, nextHandlers: StreamHandlers) => {
    handlers = nextHandlers
    return {
      abort: jest.fn(),
      getRunId: () => 'run-123',
      getOffset: () => 0
    }
  })

  const screen = await render(
    <StreamProvider>
      <Probe />
    </StreamProvider>
  )

  await act(async () => {
    screen.getByText('send').props.onPress()
  })

  expect(mockAppendLocalMessage).toHaveBeenCalledWith(
    expect.objectContaining({
      role: 'user',
      content: 'Hej Jarvis'
    })
  )
  expect(mockStartStream).toHaveBeenCalledWith(
    {
      config,
      sessionId: 'session-1',
      message: 'Hej Jarvis',
      mode: 'chat'
    },
    expect.any(Object)
  )

  await act(async () => {
    handlers?.onEvent({
      type: 'message_start',
      message: {
        id: 'run-123',
        model: 'deepseek',
        provider: 'ollama',
        lane: 'primary',
        session_id: 'session-1',
        usage: { input_tokens: 2, output_tokens: 0 }
      }
    } satisfies StreamEvent)
  })

  await waitFor(() => expect(screen.getByText('working')).toBeTruthy())
  expect(screen.getByText('run-123')).toBeTruthy()
})

it('den optimistiske besked bærer vedhæftningerne — billedet vises straks', async () => {
  // `MessageList` læser brugerens billeder ud af `content_json`. Uden blokkene
  // her stod den lokale besked tom, og uploaden dukkede først op da serverens
  // persisterede kopi overtog den — altså ved run-slut (målt 27/9-2026).
  const screen = await render(
    <StreamProvider>
      <Probe />
    </StreamProvider>
  )

  await act(async () => {
    screen.getByText('send-med-billede').props.onPress()
  })

  expect(mockAppendLocalMessage).toHaveBeenCalledWith(
    expect.objectContaining({
      role: 'user',
      content: 'her ser du',
      content_json: [expect.objectContaining({ type: 'image', attachment_id: '6a048f50' })]
    })
  )
})

it('uden vedhæftninger sættes ingen tom blok-liste', async () => {
  // En tom liste ville se ud som om beskeden HAVDE blokke. Feltet skal være
  // fraværende, så `parseBlocks` falder tilbage på `content`.
  const screen = await render(
    <StreamProvider>
      <Probe />
    </StreamProvider>
  )

  await act(async () => {
    screen.getByText('send').props.onPress()
  })

  const kald = mockAppendLocalMessage.mock.calls[
    mockAppendLocalMessage.mock.calls.length - 1
  ]?.[0] as { content_json?: unknown }
  expect(kald.content_json).toBeUndefined()
})

it('aborts and cancels the active run when stopped', async () => {
  const abort = jest.fn()
  mockStartStream.mockReturnValue({
    abort,
    getRunId: () => 'run-123',
    getOffset: () => 0
  })

  const screen = await render(
    <StreamProvider>
      <Probe />
    </StreamProvider>
  )

  await waitFor(() => expect(screen.getByText('send')).toBeTruthy())

  await act(async () => {
    screen.getByText('send').props.onPress()
  })
  await act(async () => {
    await screen.getByText('stop').props.onPress()
  })

  expect(abort).toHaveBeenCalledTimes(1)
  expect(mockCancelRun).toHaveBeenCalledWith(config, 'run-123')
  expect(screen.getByText('interrupted')).toBeTruthy()
})

it('persists partial assistant output when a stream is interrupted', async () => {
  let handlers: StreamHandlers | undefined
  mockStartStream.mockImplementation((_request: unknown, nextHandlers: StreamHandlers) => {
    handlers = nextHandlers
    return {
      abort: jest.fn(),
      getRunId: () => 'run-123',
      getOffset: () => 0
    }
  })

  const screen = await render(
    <StreamProvider>
      <Probe />
    </StreamProvider>
  )

  await act(async () => {
    screen.getByText('send').props.onPress()
  })
  await act(async () => {
    handlers?.onEvent({
      type: 'message_start',
      message: {
        id: 'run-123',
        model: 'deepseek',
        provider: 'ollama',
        lane: 'primary',
        session_id: 'session-1',
        usage: { input_tokens: 2, output_tokens: 0 }
      }
    } satisfies StreamEvent)
    handlers?.onEvent({
      type: 'content_block_start',
      index: 0,
      content_block: { type: 'text', text: '' }
    } satisfies StreamEvent)
    handlers?.onEvent({
      type: 'content_block_delta',
      index: 0,
      delta: { type: 'text_delta', text: 'Delvist svar' }
    } satisfies StreamEvent)
    handlers?.onInterrupted?.()
  })

  expect(mockAppendLocalMessage).toHaveBeenCalledWith(
    expect.objectContaining({
      role: 'assistant',
      content: 'Delvist svar'
    })
  )
  expect(screen.getByText('interrupted')).toBeTruthy()
})

it('marks the stream interrupted even when server cancel fails', async () => {
  const abort = jest.fn()
  mockCancelRun.mockRejectedValueOnce(new Error('cancel failed'))
  mockStartStream.mockReturnValue({
    abort,
    getRunId: () => 'run-123',
    getOffset: () => 0
  })

  const screen = await render(
    <StreamProvider>
      <Probe />
    </StreamProvider>
  )

  await act(async () => {
    screen.getByText('send').props.onPress()
  })
  await act(async () => {
    await screen.getByText('stop').props.onPress()
  })

  expect(abort).toHaveBeenCalledTimes(1)
  expect(mockCancelRun).toHaveBeenCalledWith(config, 'run-123')
  expect(screen.getByText('interrupted')).toBeTruthy()
})

it('captures approval requests and posts explicit decisions', async () => {
  let handlers: StreamHandlers | undefined
  mockStartStream.mockImplementation((_request: unknown, nextHandlers: StreamHandlers) => {
    handlers = nextHandlers
    return {
      abort: jest.fn(),
      getRunId: () => 'run-123',
      getOffset: () => 0
    }
  })

  const screen = await render(
    <StreamProvider>
      <Probe />
    </StreamProvider>
  )

  await act(async () => {
    screen.getByText('send').props.onPress()
  })
  await act(async () => {
    handlers?.onEvent({
      type: 'system_event',
      kind: 'approval_request',
      payload: {
        approval_id: 'approval-1',
        tool: 'shell',
        message: 'Tillad kommando?',
        detail: 'pwd'
      }
    } satisfies StreamEvent)
  })

  expect(screen.getByText('Tillad kommando?')).toBeTruthy()

  await act(async () => {
    await screen.getByText('approve').props.onPress()
  })

  expect(mockApproveTool).toHaveBeenCalledWith(config, 'approval-1')
  expect(screen.getByText('no-approval')).toBeTruthy()
})

// ── Session-binding paa mobil-approval (22/12-2026) ────────────────────────
//
// Foer manglede ApprovalViewModel helt `sessionId`, og `opsamlVentende` smed
// `k.sessionId` vaek. En godkendelse fra én samtale landede derfor i en anden.
it('binder approval_request til serverens session_id (med send-session som fallback)', async () => {
  const { screen, h } = await medAabenStroem()
  await act(async () => {
    h()?.onEvent({
      type: 'system_event',
      kind: 'approval_request',
      payload: {
        approval_id: 'a-srv',
        tool: 'shell',
        message: 'Tillad?',
        session_id: 'session-server'
      }
    } satisfies StreamEvent)
  })
  expect(screen.getByText('approval-session:session-server')).toBeTruthy()

  await act(async () => {
    h()?.onEvent({
      type: 'system_event',
      kind: 'approval_request',
      payload: {
        approval_id: 'a-lokal',
        tool: 'shell',
        message: 'Tillad lokal?'
      }
    } satisfies StreamEvent)
  })
  expect(screen.getByText('approval-session:session-1')).toBeTruthy()
})

it('opsamlVentende bevarer sessionId fra serveren og opdaterer ved nyt approvalId', async () => {
  mockHentVentendeGodkendelse
    .mockResolvedValueOnce({ approvalId: 'a-1', tool: 'bash', detail: 'ls', sessionId: 'session-a' })
    .mockResolvedValueOnce({ approvalId: 'a-2', tool: 'bash', detail: 'pwd', sessionId: 'session-b' })

  const screen = await render(<StreamProvider><Probe /></StreamProvider>)
  await act(async () => { await screen.getByText('opsaml').props.onPress() })
  expect(screen.getByText('approval-session:session-a')).toBeTruthy()

  await act(async () => { await screen.getByText('opsaml').props.onPress() })
  expect(screen.getByText('approval-session:session-b')).toBeTruthy()
})

async function medAabenStroem() {
  let handlers: StreamHandlers | undefined
  mockStartStream.mockImplementation((_r: unknown, next: StreamHandlers) => {
    handlers = next
    return { abort: jest.fn(), getRunId: () => 'run-1', getOffset: () => 0 }
  })
  const screen = await render(<StreamProvider><Probe /></StreamProvider>)
  await act(async () => { screen.getByText('send').props.onPress() })
  return { screen, h: () => handlers }
}

it('godkendelseskortet forsvinder MED DET SAMME — ogsaa naar vaerktoejet koerer laenge', async () => {
  // `/chat/approvals/{id}/approve` KOERER vaerktoejet og svarer foerst naar det
  // er faerdigt. Ventede vi paa svaret foer vi ryddede kortet, blev
  // spoergsmaalet staaende i minutvis paa noget der for laengst var besvaret.
  let løsUd: (() => void) | undefined
  mockApproveTool.mockImplementation(() => new Promise<void>((r) => { løsUd = r }))
  const { screen, h } = await medAabenStroem()
  await act(async () => {
    h()?.onEvent({
      type: 'system_event', kind: 'approval_request',
      payload: { approval_id: 'a-2', tool: 'shell', message: 'Tillad?', detail: 'sleep 300' },
    } satisfies StreamEvent)
  })
  expect(screen.getByText('Tillad?')).toBeTruthy()

  // TRYK - men lad kaldet HAENGE. Kortet skal vaere vaek allerede nu.
  await act(async () => { void screen.getByText('approve').props.onPress() })
  expect(screen.getByText('no-approval')).toBeTruthy()
  await act(async () => { løsUd?.() })
})

it('det samme gaelder AFVIS — «uanset valg»', async () => {
  let løsUd: (() => void) | undefined
  mockDenyTool.mockImplementation(() => new Promise<void>((r) => { løsUd = r }))
  const { screen, h } = await medAabenStroem()
  await act(async () => {
    h()?.onEvent({
      type: 'system_event', kind: 'approval_request',
      payload: { approval_id: 'a-3', tool: 'shell', message: 'Tillad?', detail: 'rm' },
    } satisfies StreamEvent)
  })
  await act(async () => { void screen.getByText('deny').props.onPress() })
  expect(screen.getByText('no-approval')).toBeTruthy()
  await act(async () => { løsUd?.() })
})

function ErrorProbe() {
  const { streamError, clearError, send } = useStream()
  return (
    <>
      <Text>{streamError ? `err:${streamError.code}:${streamError.severity}` : 'no-err'}</Text>
      <Text>{streamError?.retryable ? 'retryable' : 'not-retryable'}</Text>
      <Text onPress={() => send(config, 'session-1', 'Hej')}>send</Text>
      <Text onPress={() => clearError()}>clear</Text>
    </>
  )
}

it('fanger backendens error-system_event som struktureret streamError; clearError rydder', async () => {
  let handlers: StreamHandlers | undefined
  mockStartStream.mockImplementation((_r: unknown, h: StreamHandlers) => {
    handlers = h
    return { abort: jest.fn(), getRunId: () => 'run-123' }
  })
  const screen = await render(
    <StreamProvider>
      <ErrorProbe />
    </StreamProvider>
  )
  await act(async () => { screen.getByText('send').props.onPress() })
  await act(async () => {
    handlers?.onEvent({
      type: 'system_event',
      kind: 'error',
      payload: { type: 'error', code: 'provider_rate_limited', severity: 'warning',
                 message: 'Rate-limited', fix_hint: 'Vent', retryable: true,
                 correlation_id: 'run-123' }
    } as StreamEvent)
  })
  await waitFor(() => expect(screen.getByText('err:provider_rate_limited:warning')).toBeTruthy())
  expect(screen.getByText('retryable')).toBeTruthy()
  // FIX: dismiss/clearError virker.
  await act(async () => { screen.getByText('clear').props.onPress() })
  await waitFor(() => expect(screen.getByText('no-err')).toBeTruthy())
})

it('genoptager et koerende run efter baggrund — fra det offset vi naaede', async () => {
  // Fejlen: detachForBackground river ned MED VILJE, hvilket saetter
  // `closed = true` i streamClient og dermed springer dens egen offset-baserede
  // reconnect over. Ved retur blev kun BESKEDER hentet, saa en tur der stadig
  // koerte saa doed ud indtil man lukkede appen helt.
  mockStartStream.mockReturnValue({ abort: jest.fn(), getRunId: () => 'run-123', getOffset: () => 17 })
  const screen = await render(<StreamProvider><Probe /></StreamProvider>)
  await act(async () => { screen.getByText('send').props.onPress() })
  await act(async () => { screen.getByText('detach').props.onPress() })
  await act(async () => { screen.getByText('genoptag').props.onPress() })
  expect(mockStartStream).toHaveBeenCalledTimes(2)
  expect(mockStartStream.mock.calls[1][0].genoptag).toEqual({ runId: 'run-123', fromIdx: 17 })
})

it('detach to gange (iOS: inactive → background) beholder maerket', async () => {
  // Andet kald saa control.current = null, faldt tilbage til offset 0 og
  // overskrev det gemte — genoptagelsen spolede hele turen forfra.
  mockStartStream.mockReturnValue({ abort: jest.fn(), getRunId: () => 'run-123', getOffset: () => 17 })
  const screen = await render(<StreamProvider><Probe /></StreamProvider>)
  await act(async () => { screen.getByText('send').props.onPress() })
  await act(async () => { screen.getByText('detach').props.onPress() })
  await act(async () => { screen.getByText('detach').props.onPress() })
  await act(async () => { screen.getByText('genoptag').props.onPress() })
  expect(mockStartStream.mock.calls[1][0].genoptag).toEqual({ runId: 'run-123', fromIdx: 17 })
})

it('skift til en ANDEN samtale slipper stroemmen — ingen «arbejder» med over', async () => {
  // 17/9-2026 paa Moto'en: en ny samtale viste Godmorgens live-svar, stod paa
  // «arbejder» og lagde beskeden i koe til det andet run var faerdigt.
  const abort = jest.fn()
  mockStartStream.mockReturnValue({ abort, getRunId: () => 'run-1', getOffset: () => 4 })
  const screen = await render(<StreamProvider><Probe /></StreamProvider>)
  await act(async () => { screen.getByText('send').props.onPress() })
  expect(screen.getByText('ejer:session-1')).toBeTruthy()

  await act(async () => { screen.getByText('bliv').props.onPress() })
  expect(abort).not.toHaveBeenCalled()

  await act(async () => { screen.getByText('forlad').props.onPress() })
  expect(abort).toHaveBeenCalled()
  expect(screen.getByText('idle')).toBeTruthy()
  expect(screen.getByText('ejer:ingen')).toBeTruthy()
  // Og der er intet at «genoptage» for den forladte samtale bagefter.
  await act(async () => { screen.getByText('genoptag').props.onPress() })
  expect(mockStartStream).toHaveBeenCalledTimes(1)
})

it('genoptager IKKE naar der ikke var noget at genoptage', async () => {
  // Kontrolarm. Uden den ville en genoptagelse der altid fyrede bestaa ovenfor.
  const screen = await render(<StreamProvider><Probe /></StreamProvider>)
  await act(async () => { screen.getByText('genoptag').props.onPress() })
  expect(mockStartStream).not.toHaveBeenCalled()
})

// ─────────────────────────────────────────────────────────────────────────
// Fase 10, kriterium 3: «fences late old-generation callbacks»
//
// `follow()` afbroed den forrige, men handler-closuren havde ingen
// identitets-kontrol. En sen `onEvent` fra den afbrudte kunne stadig skrive i
// tilstanden — og rejse en GODKENDELSES-dialog for et kald ingen venter paa.
//
// Og `onComplete`/`onError` satte `followControl.current = null` UBETINGET, saa
// en gammel follows sene afslutning gjorde den NYE uafbrydelig.
// ─────────────────────────────────────────────────────────────────────────

describe('generations-hegn paa follow', () => {
  const { followSession } = jest.requireMock('../lib/streamClient') as {
    followSession: jest.Mock
  }

  function FollowProbe() {
    const { follow, approval } = useStream()
    return (
      <>
        <Text>{`godkendelse:${approval?.tool ?? 'ingen'}`}</Text>
        <Text onPress={() => follow(config, 's')}>start-follow</Text>
      </>
    )
  }

  /** Saml ALLE follow-generationer med hver sine handlers. */
  function alleFollows() {
    const gen: { h: StreamHandlers; abort: jest.Mock }[] = []
    followSession.mockImplementation((_c: unknown, _s: unknown, h: StreamHandlers) => {
      const abort = jest.fn()
      gen.push({ h, abort })
      return { abort, getRunId: () => null, getOffset: () => 0 }
    })
    return gen
  }

  afterEach(() => { followSession.mockReset() })

  it('en AFLOEST follow rejser ikke en godkendelses-dialog', async () => {
    const gen = alleFollows()
    const skaerm = await render(<StreamProvider><FollowProbe /></StreamProvider>)
    await act(async () => { skaerm.getByText('start-follow').props.onPress() })
    await act(async () => { skaerm.getByText('start-follow').props.onPress() })
    expect(gen.length).toBe(2)
    expect(gen[0]!.abort).toHaveBeenCalled()

    // Den FOERSTE, afbrudte follow leverer en sen godkendelses-anmodning.
    await act(async () => {
      gen[0]!.h.onEvent({
        type: 'system_event', kind: 'approval_request',
        payload: { approval_id: 'a1', tool: 'spoegelse', message: 'm' }
      } as StreamEvent)
    })
    expect(JSON.stringify(skaerm.toJSON())).toContain('godkendelse:ingen')
  })

  it('den AKTUELLE follow rejser den stadig — hegnet maa ikke slukke den', async () => {
    const gen = alleFollows()
    const skaerm = await render(<StreamProvider><FollowProbe /></StreamProvider>)
    await act(async () => { skaerm.getByText('start-follow').props.onPress() })
    await act(async () => { skaerm.getByText('start-follow').props.onPress() })

    await act(async () => {
      gen[1]!.h.onEvent({
        type: 'system_event', kind: 'approval_request',
        payload: { approval_id: 'a2', tool: 'aegte', message: 'm' }
      } as StreamEvent)
    })
    expect(JSON.stringify(skaerm.toJSON())).toContain('godkendelse:aegte')
  })

  it('en gammel follows onComplete goer ikke den nye uafbrydelig', async () => {
    const gen = alleFollows()
    const skaerm = await render(<StreamProvider><FollowProbe /></StreamProvider>)
    await act(async () => { skaerm.getByText('start-follow').props.onPress() })
    await act(async () => { skaerm.getByText('start-follow').props.onPress() })

    // Den gamle afslutter sent. Uden hegnet nulstilledes `followControl`, og
    // den NYE kunne derefter ikke afbrydes af en tredje follow.
    await act(async () => { gen[0]!.h.onComplete?.() })
    await act(async () => { skaerm.getByText('start-follow').props.onPress() })
    expect(gen[1]!.abort).toHaveBeenCalled()
  })

  it('en gammel follows onError goer heller ikke den nye uafbrydelig', async () => {
    // Samme vej ind, anden doer ud. `onError` nulstillede ogsaa
    // `followControl.current` ubetinget.
    const gen = alleFollows()
    const skaerm = await render(<StreamProvider><FollowProbe /></StreamProvider>)
    await act(async () => { skaerm.getByText('start-follow').props.onPress() })
    await act(async () => { skaerm.getByText('start-follow').props.onPress() })

    await act(async () => { gen[0]!.h.onError?.(new Error('sent brud')) })
    await act(async () => { skaerm.getByText('start-follow').props.onPress() })
    expect(gen[1]!.abort).toHaveBeenCalled()
  })
})

it('stream-tekst mætter ikke JS med en render på hver hurtig skærmframe', async () => {
  const now = jest.spyOn(performance, 'now').mockReturnValue(1000)
  const frames: Array<(t: number) => void> = []
  const raf = jest.spyOn(global, 'requestAnimationFrame').mockImplementation((cb) => {
    frames.push(cb as (t: number) => void)
    return frames.length
  })
  let handlers: StreamHandlers | undefined
  mockStartStream.mockImplementation((_request: unknown, nextHandlers: StreamHandlers) => {
    handlers = nextHandlers
    return { abort: jest.fn(), getRunId: () => 'run-123', getOffset: () => 0 }
  })
  let renders = 0
  function Taeller() {
    const { state } = useStream()
    renders += 1
    return <Text testID="tekst">{state.blocks.map((b) => ('text' in b ? b.text : '')).join('')}</Text>
  }
  try {
    const screen = await render(<StreamProvider><Probe /><Taeller /></StreamProvider>)
    await act(async () => { screen.getByText('send').props.onPress() })
    await act(async () => {
      handlers?.onEvent({ type: 'message_start', message: { id: 'run-123', usage: { input_tokens: 1 } } } as StreamEvent)
      handlers?.onEvent({ type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } } as StreamEvent)
    })
    await act(async () => { frames.splice(0).forEach((frame) => frame(1040)) })
    const start = 1040
    const before = renders
    for (let i = 1; i <= 3; i++) {
      await act(async () => {
        handlers?.onEvent({ type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: 'x' } } as StreamEvent)
        frames.shift()?.(start + i * 8)
      })
    }
    expect(renders - before).toBe(0)
    // Andre monterede providers kan have en forældet RAF i køen. Dræn alle
    // callbacks; kun den aktuelle må ændre denne providers viste tekst.
    await act(async () => { frames.splice(0).forEach((frame) => frame(start + 40)) })
    expect(screen.getByTestId('tekst').props.children).toBe('xxx')
    expect(renders - before).toBe(1)
  } finally {
    raf.mockRestore()
    now.mockRestore()
  }
})

it('foreløbige syntese-deltaer bruger samme render-begrænsning som tekst', async () => {
  const now = jest.spyOn(performance, 'now').mockReturnValue(1000)
  const frames: Array<(t: number) => void> = []
  const raf = jest.spyOn(global, 'requestAnimationFrame').mockImplementation((cb) => {
    frames.push(cb as (t: number) => void)
    return frames.length
  })
  let handlers: StreamHandlers | undefined
  mockStartStream.mockImplementation((_request: unknown, nextHandlers: StreamHandlers) => {
    handlers = nextHandlers
    return { abort: jest.fn(), getRunId: () => 'run-123', getOffset: () => 0 }
  })
  let renders = 0
  function Taeller() {
    const { state } = useStream()
    renders += 1
    return <Text>{state.provisionalText}</Text>
  }
  try {
    const screen = await render(<StreamProvider><Probe /><Taeller /></StreamProvider>)
    await act(async () => { screen.getByText('send').props.onPress() })
    await act(async () => {
      handlers?.onEvent({ type: 'message_start', message: { id: 'run-123', usage: { input_tokens: 1 } } } as StreamEvent)
    })
    const before = renders
    for (let i = 1; i <= 3; i++) {
      await act(async () => {
        handlers?.onEvent({ type: 'system_event', kind: 'provisional_text_delta', payload: { run_id: 'run-123', delta: 'x' } })
        frames.shift()?.(1000 + i * 8)
      })
    }
    expect(renders - before).toBe(0)
    await act(async () => { frames.splice(0).forEach((frame) => frame(1040)) })
    expect(screen.getByText('xxx')).toBeTruthy()
  } finally {
    raf.mockRestore()
    now.mockRestore()
  }
})
it('reports send acceptance only once an actual run identity arrives', async () => {
  const accepted = jest.fn(), rejected = jest.fn()
  function ReceiptProbe() {
    const { send } = useStream()
    return <Text onPress={() => send(config, 'session-1', 'canonical paste', { onAccepted: accepted, onRejected: rejected })}>receipt-send</Text>
  }
  const screen = await render(<StreamProvider><ReceiptProbe /></StreamProvider>)
  await act(async () => { screen.getByText('receipt-send').props.onPress() })
  const handlers = mockStartStream.mock.calls[0][1] as StreamHandlers
  expect(accepted).not.toHaveBeenCalled()
  await act(async () => { handlers.onRunId?.('actual-run'); handlers.onRunId?.('actual-run') })
  expect(accepted).toHaveBeenCalledTimes(1)
  await act(async () => { handlers.onError?.(new Error('later stream failure')) })
  expect(rejected).not.toHaveBeenCalled()
})

describe('oplæsning følger ét færdigt run', () => {
  function LastWords() {
    const { completed } = useStream()
    return <Text testID="last-words">{completed ? completed.runId + '/' + completed.text : 'empty'}</Text>
  }

  function fastAnswer(handler: StreamHandlers, runId: string) {
    handler.onEvent({ type: 'message_start', message: { id: runId, usage: { input_tokens: 1 } } } as StreamEvent)
    handler.onEvent({ type: 'content_block_start', index: 0, content_block: { type: 'thinking', thinking: 'Privat' } })
    handler.onEvent({ type: 'content_block_start', index: 2, content_block: { type: 'text', text: 'Hej' } })
    handler.onEvent({ type: 'content_block_delta', index: 2, delta: { type: 'text_delta', text: ' verden!' } })
    handler.onEvent({ type: 'message_stop' })
  }

  it('gemmer sidste tekst før tømning, også ved delta og stop i samme frame', async () => {
    const view = await render(<StreamProvider><Probe /><LastWords /></StreamProvider>)
    await act(async () => { view.getByText('send').props.onPress() })
    const first = mockStartStream.mock.calls[0][1] as StreamHandlers
    await act(async () => fastAnswer(first, 'a'))
    expect(view.getByTestId('last-words').props.children).toBe('a/Hej verden!')
    await act(async () => { view.getByText('send').props.onPress() })
    expect(view.getByTestId('last-words').props.children).toBe('empty')
    await act(async () => fastAnswer(first, 'a'))
    expect(view.getByTestId('last-words').props.children).toBe('empty')
    const second = mockStartStream.mock.calls[1][1] as StreamHandlers
    await act(async () => fastAnswer(second, 'b'))
    expect(view.getByTestId('last-words').props.children).toBe('b/Hej verden!')
    await act(async () => { view.getByText('forlad').props.onPress() })
    expect(view.getByTestId('last-words').props.children).toBe('empty')
    expect(mockCancelRun).not.toHaveBeenCalled()
  })

  it('ignorerer sene kvitteringer og svar efter skift til en anden session', async () => {
    const accepted = jest.fn()
    function Start() {
      const { send } = useStream()
      return <Text onPress={() => send(config, 'session-1', 'Tale', { onAccepted: accepted })}>Tale</Text>
    }
    const view = await render(<StreamProvider><Probe /><Start /><LastWords /></StreamProvider>)
    await act(async () => { view.getByText('Tale').props.onPress() })
    const first = mockStartStream.mock.calls[0][1] as StreamHandlers
    await act(async () => { view.getByText('forlad').props.onPress() })
    await act(async () => { first.onRunId?.('a'); fastAnswer(first, 'a') })
    expect(accepted).not.toHaveBeenCalled()
    expect(view.getByTestId('last-words').props.children).toBe('empty')
    expect(mockCancelRun).not.toHaveBeenCalled()
  })
})

it('giver kun den bekræftede afsender talesvaret før blokke ryddes',async()=>{
  const answer=jest.fn()
  function Probe() {
    const {send} = useStream()
    return <Text onPress={()=>send(config,'session-1','hej',{onVoiceAnswer:answer})}>test-live</Text>
  }
  const screen=await render(<StreamProvider><Probe/></StreamProvider>)
  await act(async()=>{screen.getByText('test-live').props.onPress()})
  const handlers=mockStartStream.mock.calls[0][1] as StreamHandlers
  await act(async()=>{
    handlers.onRunId?.('outer')
    handlers.onEvent({type:'message_start',message:{id:'outer',usage:{input_tokens:1}}} as StreamEvent)
    handlers.onRunId?.('inner')
    handlers.onEvent({type:'system_event',kind:'run',payload:{run_id:'inner'}})
    handlers.onEvent({type:'content_block_start',index:0,content_block:{type:'thinking',thinking:'privat'}})
    handlers.onEvent({type:'content_block_start',index:1,content_block:{type:'text',text:'Hej igen!'}})
    handlers.onEvent({type:'message_stop'})
    handlers.onEvent({type:'message_stop'})
  })
  expect(answer.mock.calls).toEqual([['Hej igen!']])
})
