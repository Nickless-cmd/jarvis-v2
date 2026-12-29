import {
  ApiError,
  apiFetch,
  approveTool,
  createSession,
  denyTool,
  getSession,
  _nulstilSessionCache,
  _nulstilWhoamiCache,
  googleLinkStart,
  googleLoginResult,
  googleLoginStart,
  health,
  listSessions,
  renameSession,
  setSessionFlags,
  setNotifikation,
  hentNotifikationer,
  cancelRunById,
  getActiveRunSnapshot,
  kortModelNavn,
  steerRun,
  whoami,
  getMessageReactionPreference,
  getReactionState,
  getAssistantReactions,
  sendMessageReaction,
} from './apiClient'
import type { ApiConfig } from './types'

const config: ApiConfig = {
  apiBaseUrl: 'https://api.srvlab.dk/',
  authToken: 'token'
}

beforeEach(() => {
  global.fetch = jest.fn()
})

describe('emoji-reaktioner bruger den eksisterende session-scopede API', () => {
  it('henter egne reaktioner og revisioner efter genindlæsning og filtrerer ugyldige værdier', async () => {
    ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, status: 200, json: async () => ({ reactions: { m1: '👍', m2: 3 }, revisions: { m1: 1, m3: 4 } }) })
    await expect(getReactionState(config, 's1')).resolves.toEqual({ reactions: { m1: '👍' }, revisions: { m1: 1, m3: 4 } })
    expect(global.fetch).toHaveBeenCalledWith('https://api.srvlab.dk/chat/sessions/s1/reaction-state', expect.any(Object))
  })

  it('henter Jarvis\' reaktioner fra deres egen endpoint', async () => {
    ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, status: 200, json: async () => ({ reactions: { u1: '🙏' } }) })
    await expect(getAssistantReactions(config, 's1')).resolves.toEqual({ u1: '🙏' })
    expect(global.fetch).toHaveBeenCalledWith('https://api.srvlab.dk/chat/sessions/s1/assistant-reactions', expect.any(Object))
  })

  it('sender set/replace/retract til den eksisterende endpoint med session-scope', async () => {
    ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, status: 200, json: async () => ({ status: 'ok', reaction: '❤️' }) })
    await sendMessageReaction(config, 'm/1', '❤️', 's1', 2)
    expect(global.fetch).toHaveBeenCalledWith('https://api.srvlab.dk/chat/messages/m%2F1/reaction', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ reaction: '❤️', session_id: 's1', expected_revision: 2 }),
    }))
  })

  it('overholder den fælles brugerpræference', async () => {
    ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, status: 200, json: async () => ({ message_reactions_enabled: false }) })
    await expect(getMessageReactionPreference(config)).resolves.toBe(false)
    expect(global.fetch).toHaveBeenCalledWith('https://api.srvlab.dk/api/chat-flow/preferences', expect.any(Object))
  })
})

it('reads active run snapshots for resumable mobile UI', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({
      sessions: [{ session_id: 's1', run_id: 'r1', status: 'working' }]
    })
  })

  await expect(getActiveRunSnapshot(config)).resolves.toEqual([
    { sessionId: 's1', runId: 'r1', status: 'working' }
  ])
})

it('adds bearer token and reads whoami', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({
      user_id: 'u1',
      user_display_name: 'Bjørn',
      role: 'owner'
    })
  })

  await expect(whoami(config)).resolves.toEqual({
    user_id: 'u1',
    display_name: 'Bjørn',
    role: 'owner'
  })
  expect(global.fetch).toHaveBeenCalledWith(
    expect.stringContaining('/api/whoami'),
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token'
      })
    })
  )
})

it('unwraps session list variants', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({
      items: [{ id: 's1', title: 'T', updated_at: 'now' }]
    })
  })

  await expect(listSessions(config)).resolves.toHaveLength(1)
})

it('unwraps created session', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({
      session: { id: 's2', title: 'Ny', updated_at: 'now' }
    })
  })

  await expect(createSession(config)).resolves.toMatchObject({ id: 's2' })
})

it('reads a session with messages', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({
      session: {
        id: 's2',
        title: 'Ny',
        updated_at: 'now',
        messages: [{ id: 'm1', role: 'user', content: 'Hej', created_at: 'now' }]
      }
    })
  })

  await expect(getSession(config, 's2')).resolves.toEqual({
    session: {
      id: 's2',
      title: 'Ny',
      updated_at: 'now',
      messages: [{ id: 'm1', role: 'user', content: 'Hej', created_at: 'now' }]
    },
    messages: [{ id: 'm1', role: 'user', content: 'Hej', created_at: 'now' }],
    uaendret: false
  })
})

/** 19/9-2026: sessionen var 21,5 MB, og telefonen hentede den HELE ved hver
 *  poll — RN har ingen HTTP-cache. Nu sendes ETag'en tilbage, og et 304
 *  genbruger det vi har. */
it('revaliderer sessionen med ETag og genbruger svaret ved 304', async () => {
  _nulstilSessionCache()
  const krop = { session: { id: 's3', title: 'T', updated_at: 'now', messages: [{ id: 'm1', role: 'user', content: 'Hej', created_at: 'now' }] } }
  const f = global.fetch as jest.Mock
  f.mockResolvedValueOnce({ ok: true, status: 200, headers: { get: (h: string) => (h === 'etag' ? 'W/"v1"' : null) }, json: async () => krop })
  const foerste = await getSession(config, 's3')
  expect(foerste.uaendret).toBe(false)
  expect(f.mock.calls.at(-1)[1].headers['If-None-Match']).toBeUndefined()

  f.mockResolvedValueOnce({ ok: false, status: 304, headers: { get: () => 'W/"v1"' }, json: async () => { throw new Error('tom') } })
  const anden = await getSession(config, 's3')
  expect(f.mock.calls.at(-1)[1].headers['If-None-Match']).toBe('W/"v1"')
  expect(anden.uaendret).toBe(true)
  expect(anden.messages).toBe(foerste.messages)

  // En ANDEN session får ikke s3's ETag med.
  f.mockResolvedValueOnce({ ok: true, status: 200, headers: { get: () => null }, json: async () => ({ session: { id: 's4', messages: [] } }) })
  await getSession(config, 's4')
  expect(f.mock.calls.at(-1)[1].headers['If-None-Match']).toBeUndefined()
})

/** 20/9-2026: fem samtidige kopier af forbindelses-tjekket gav 1.192
 *  whoami-kald i timen. De deler nu svaret i 10 sekunder. */
describe('whoami deles', () => {
  const svar = { user_id: 'u1', display_name: 'Bjørn', role: 'owner' }

  beforeEach(() => { _nulstilWhoamiCache() })
  afterEach(() => { _nulstilWhoamiCache() })

  it('fem samtidige kald bliver til ÉT', async () => {
    const f = global.fetch as jest.Mock
    f.mockResolvedValue({ ok: true, status: 200, headers: { get: () => null }, json: async () => svar })
    const alle = await Promise.all(Array.from({ length: 5 }, () => whoami(config)))
    expect(f).toHaveBeenCalledTimes(1)
    expect(alle.every((r) => r.user_id === 'u1')).toBe(true)
  })

  it('en FEJL caches ikke — næste kald spørger igen', async () => {
    const f = global.fetch as jest.Mock
    f.mockRejectedValueOnce(new Error('net nede'))
    await expect(whoami(config)).rejects.toBeInstanceOf(ApiError)
    f.mockResolvedValueOnce({ ok: true, status: 200, headers: { get: () => null }, json: async () => svar })
    await expect(whoami(config)).resolves.toMatchObject({ user_id: 'u1' })
    expect(f).toHaveBeenCalledTimes(2)
  })

  it('et ANDET token deler ikke svaret', async () => {
    const f = global.fetch as jest.Mock
    f.mockResolvedValue({ ok: true, status: 200, headers: { get: () => null }, json: async () => svar })
    await whoami(config)
    await whoami({ ...config, authToken: 'et-andet-token' })
    expect(f).toHaveBeenCalledTimes(2)
  })
})

it('classifies auth errors', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: false,
    status: 401,
    json: async () => ({})
  })

  await expect(whoami(config)).rejects.toMatchObject(new ApiError('auth', 'HTTP 401', 401))
})

it('posts explicit approval decisions', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({})
  })

  await approveTool(config, 'approval 1')
  await denyTool(config, 'approval 2')

  expect(global.fetch).toHaveBeenNthCalledWith(
    1,
    expect.stringContaining('/chat/approvals/approval%201/approve'),
    expect.objectContaining({ method: 'POST' })
  )
  expect(global.fetch).toHaveBeenNthCalledWith(
    2,
    expect.stringContaining('/chat/approvals/approval%202/deny'),
    expect.objectContaining({ method: 'POST' })
  )
})

it('styrer og afbryder aktive runs via run-id endpoints', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ ok: true, run_id: 'run/1', queued: true })
  })

  await steerRun(config, 'run/1', 'brug den lille løsning')
  await cancelRunById(config, 'run/1')
  await steerRun(config, 'run/1', 'ja', 'ask:abc')
  expect(global.fetch).toHaveBeenNthCalledWith(3, expect.stringContaining('/steer'),
    expect.objectContaining({ body: JSON.stringify({ content: 'ja', idempotency_key: 'ask:abc' }) }))

  expect(global.fetch).toHaveBeenNthCalledWith(
    1,
    expect.stringContaining('/chat/runs/run%2F1/steer'),
    expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ content: 'brug den lille løsning' })
    })
  )
  expect(global.fetch).toHaveBeenNthCalledWith(
    2,
    expect.stringContaining('/chat/runs/run%2F1/cancel'),
    expect.objectContaining({ method: 'POST' })
  )
})

it('checks API health without bearer auth', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: true,
    status: 200
  })

  await expect(health('https://api.srvlab.dk/')).resolves.toBe(true)
  expect(global.fetch).toHaveBeenCalledWith(
    'https://api.srvlab.dk/health',
    expect.objectContaining({
      headers: { Accept: 'application/json' }
    })
  )
})

it('starts Google login without bearer auth and polls the result', async () => {
  ;(global.fetch as jest.Mock)
    .mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ authorize_url: 'https://accounts.google.com/o/oauth2/v2/auth', nonce: 'n1' })
    })
    .mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ status: 'ok', token: 'jarvis-token', role: 'member', user_id: 'u1' })
    })

  await expect(googleLoginStart('https://api.srvlab.dk/', 'jarvis-mobile')).resolves.toEqual({
    authorize_url: 'https://accounts.google.com/o/oauth2/v2/auth',
    nonce: 'n1'
  })
  await expect(googleLoginResult('https://api.srvlab.dk/', 'n1')).resolves.toEqual({
    status: 'ok',
    token: 'jarvis-token',
    role: 'member',
    user_id: 'u1'
  })

  expect(global.fetch).toHaveBeenNthCalledWith(
    1,
    'https://api.srvlab.dk/api/auth/google/start?app_id=jarvis-mobile'
  )
  expect(global.fetch).toHaveBeenNthCalledWith(
    2,
    'https://api.srvlab.dk/api/auth/google/result?nonce=n1'
  )
})

it('starts Google account linking with bearer auth', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ authorize_url: 'https://accounts.google.com/link', nonce: 'link-nonce' })
  })

  await expect(googleLinkStart(config)).resolves.toEqual({
    authorize_url: 'https://accounts.google.com/link',
    nonce: 'link-nonce'
  })
  expect(global.fetch).toHaveBeenCalledWith(
    expect.stringContaining('/api/auth/google/link/start'),
    expect.objectContaining({
      headers: expect.objectContaining({
        Authorization: 'Bearer token'
      })
    })
  )
})

describe('serverens forklaring når et kald fejler', () => {
  const cfg = { apiBaseUrl: 'https://x.test', authToken: 't' } as never

  function svar(status: number, body: unknown) {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false, status,
      json: async () => body,
    }) as never
  }

  it('bruger detail frem for statuskoden', async () => {
    // Set live: en godkendelse afvist som «stale» viste sig som «HTTP 409».
    svar(409, { detail: 'Capability approval request is stale and must be recreated' })
    await expect(apiFetch(cfg, '/x')).rejects.toThrow(/stale and must be recreated/)
  })

  it('falder tilbage til koden når kroppen ikke er JSON', async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false, status: 409,
      json: async () => { throw new Error('ikke json') },
    }) as never
    await expect(apiFetch(cfg, '/x')).rejects.toThrow(/HTTP 409/)
  })

  it('tager første besked i en validerings-liste', async () => {
    svar(422, { detail: [{ msg: 'field required' }] })
    await expect(apiFetch(cfg, '/x')).rejects.toThrow(/field required/)
  })

  it('tom detail giver stadig en brugbar besked', async () => {
    svar(409, { detail: '   ' })
    await expect(apiFetch(cfg, '/x')).rejects.toThrow(/HTTP 409/)
  })
})

// Målt 19/9-2026: omdøb og fastgør/arkivér sendte JSON.stringify(...) gennem
// `apiFetch`, der stringifyer selv. Serveren fik en STRENG og svarede 422 —
// de tre punkter i samtalemenuen har aldrig virket på telefonen.
describe('samtale-handlingerne sender et OBJEKT, ikke en streng', () => {
  const svar = { ok: true, status: 200, json: async () => ({}) }
  it('omdøb', async () => {
    ;(global.fetch as jest.Mock).mockResolvedValue(svar)
    await renameSession(config, 's1', 'Nyt navn')
    expect(JSON.parse((global.fetch as jest.Mock).mock.calls[0][1].body)).toEqual({ title: 'Nyt navn' })
  })
  it('fastgør/arkivér', async () => {
    ;(global.fetch as jest.Mock).mockResolvedValue(svar)
    await setSessionFlags(config, 's1', { pinned: true })
    expect(JSON.parse((global.fetch as jest.Mock).mock.calls[0][1].body)).toEqual({ pinned: true })
  })
})

// V4: mobilen kunne ikke rydde en notifikation — desk kunne, via /set.
// `run_done` og alt med `kilde='egen'` (fx `release`) lukkes aldrig af
// hydreringen; de kræver et eksplicit /set, ellers sidder tælleren fast og
// vokser, indtil man åbner desk.
it('setNotifikation rydder en post via POST /notifikationer/{id}/set', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({ ok: true, status: 200, json: async () => ({}) })
  await setNotifikation(config, 'n1')
  expect(global.fetch).toHaveBeenCalledWith(
    'https://api.srvlab.dk/notifikationer/n1/set',
    expect.objectContaining({ method: 'POST' }),
  )
})

// V6: «tom» maa ikke ligne «brudt». Serveren svarer nu 401 (ikke et tomt
// 200-svar) ved manglende/udloebet bruger-binding for GET /notifikationer.
// apiFetch skal KASTE — ikke returnere noget der ligner et gyldigt, tomt
// svar — saa ChatScreen's `.catch(() => setNotifFejl(true))` rammer sin
// fejl-gren, og ActivityCenterScreen viser "kunne ikke hentes", ikke
// "Ingen notifikationer — alt er klaret".
it('hentNotifikationer paa 401 kaster — den stille-fejler ikke til en tom liste', async () => {
  ;(global.fetch as jest.Mock).mockResolvedValue({
    ok: false, status: 401,
    json: async () => ({}),
  })
  await expect(hentNotifikationer(config)).rejects.toMatchObject(new ApiError('auth', 'HTTP 401', 401))
})

// ── kortModelNavn (28/9-2026) ────────────────────────────────────────────
//
// Bjørn: «Istedet for deepseek så feks. V4 flash (fylder mindre)». Reglen er
// desks, ord for ord — men den var den ENESTE af de to navne-regler i mobilen
// uden en test. `shortModelLabel` i modelLabel.ts er testet men brugt ingen
// steder; denne er brugt og var ubevogtet. Det er omvendt af hvad det boer
// vaere, saa vagten flyttes hertil hvor reglen faktisk lever.
describe('kortModelNavn', () => {
  it('forkorter deepseek-modeller til det Bjoern ser: V4 Flash', () => {
    expect(kortModelNavn('deepseek', 'deepseek-v4-flash')).toBe('V4 Flash')
    expect(kortModelNavn('deepseek', 'deepseek-v4-pro')).toBe('V4 Pro')
  })

  it('fjerner ollama-cloud-suffikset', () => {
    expect(kortModelNavn('ollama', 'qwen3-coder:cloud')).toBe('qwen3-coder')
  })

  it('lader andre udbydere staa urørt', () => {
    expect(kortModelNavn('openrouter', 'gpt-5')).toBe('gpt-5')
  })

  it('beholder navnet naar der ikke er et praefiks at skaere', () => {
    // Reglen fjerner «deepseek-» MED bindestreg. Et bart «deepseek» har intet
    // praefiks at skaere, og saa staar det — hellere et langt navn end et tomt.
    expect(kortModelNavn('deepseek', 'deepseek')).toBe('deepseek')
  })
})

it('afviser kvitteringer for en anden aktiv tur eller en besked uden køplads', async () => {
  for (const receipt of [{ ok: true, queued: true, run_id: 'other' }, { ok: true, run_id: 'current' }]) {
    ;(global.fetch as jest.Mock).mockResolvedValueOnce({ ok: true, status: 200, json: async () => receipt })
    await expect(steerRun(config, 'current', 'valg', 'ask:one')).rejects.toThrow('kvittering')
  }
})

it('genbruger Chat og Code efter serverens 304, aldrig på tværs af login eller efter afvist adgang', async () => {
  _nulstilSessionCache()
  const f = global.fetch as jest.Mock
  const ok = (id: string) => ({
    ok: true, status: 200, headers: { get: () => id },
    json: async () => ({ session: { id, messages: [{ id }] } }),
  })
  const tag = () => f.mock.calls.at(-1)[1].headers['If-None-Match']
  f.mockResolvedValueOnce(ok('chat')).mockResolvedValueOnce(ok('desk'))
  const first = await getSession(config, 'chat')
  await getSession(config, 'desk')
  f.mockResolvedValueOnce({ status: 304, headers: { get: () => 'chat' } })
  expect((await getSession(config, 'chat')).messages).toBe(first.messages)
  expect(tag()).toBe('chat')
  f.mockResolvedValueOnce(ok('desk'))
  await getSession({ ...config }, 'desk')
  expect(tag()).toBeUndefined()
  f.mockResolvedValueOnce({ ok: false, status: 403, headers: { get: () => null }, json: async () => ({}) })
  await expect(getSession(config, 'desk')).rejects.toMatchObject({ statusCode: 403 })
  expect(tag()).toBe('desk')
  f.mockResolvedValueOnce(ok('desk'))
  await getSession(config, 'desk')
  expect(tag()).toBeUndefined()
})

it('sender aldrig et kort historikvindues ETag ved hentning af hele samtalen', async () => {
  _nulstilSessionCache()
  const f = global.fetch as jest.Mock
  const mock = (partial: boolean) => f.mockResolvedValueOnce({ ok: true, status: 200,
    headers: { get: () => partial ? 'window' : 'all' },
    json: async () => ({ session: { id: 'desk', messages: [], history_truncated: partial } }) })
  mock(true)
  await getSession(config, 'desk', true)
  expect(f.mock.calls.at(-1)[0]).toMatch(/desk\?history=recent$/)
  mock(false)
  await getSession(config, 'desk')
  expect(f.mock.calls.at(-1)[0]).toMatch(/desk$/)
  expect(f.mock.calls.at(-1)[1].headers['If-None-Match']).toBeUndefined()
})
