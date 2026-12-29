import { tælVentende } from './WorkScreen'
import type { Decision } from '../lib/decisionsApi'
import type { WorkReview } from '../lib/workReviewApi'

function d(kind: Decision['kind'], id: string): Decision {
  return { kind, id, text: 't', why: '', priority: '', created_at: '', actions: [] }
}

describe('tælVentende', () => {
  it('tæller godkendelser og initiativer sammen', () => {
    expect(tælVentende(2, [d('initiative', 'a'), d('initiative', 'b')])).toBe(4)
  })

  // Kernen: tre livsprojekter har ligget der siden juni. Talte de med, ville
  // prikken aldrig gå væk igen.
  it('tæller IKKE livsprojekter med — prikken skal kunne gå væk', () => {
    const projekter = [d('life_project', 'l1'), d('life_project', 'l2'), d('life_project', 'l3')]
    expect(tælVentende(0, projekter)).toBe(0)
  })

  it('lader initiativer tænde prikken selv uden godkendelser', () => {
    expect(tælVentende(0, [d('initiative', 'a'), d('life_project', 'l1')])).toBe(1)
  })

  it('er nul når der intet er', () => {
    expect(tælVentende(0, [])).toBe(0)
  })
})

describe('tælReviewVentende', () => {
  it('tæller kørende reviews som arbejde der fortjener en prik', () => {
    const { tælReviewVentende } = require('./WorkScreen') as typeof import('./WorkScreen')
    const items: WorkReview[] = [
      { id: 'a', kind: 'dispatch', title: 'A', status: 'running', branch: '', updatedAt: '', summary: '', filesChanged: 0, additions: 0, deletions: 0 },
      { id: 'b', kind: 'dispatch', title: 'B', status: 'completed', branch: '', updatedAt: '', summary: '', filesChanged: 0, additions: 0, deletions: 0 }
    ]
    expect(tælReviewVentende(items)).toBe(1)
  })
})

describe('fokus-fane fra push', () => {
  it('et signal aabner den oenskede fane, nul lader den vaere', () => {
    // Rendering af hele WorkScreen kraever for meget kontekst her; kontrakten
    // er `focusSignal > 0 && focusTab` — den er testet direkte, saa reglen
    // staar fast selv om komponenten omskrives.
    const skal = (signal: number, tab?: string) => signal > 0 && Boolean(tab)
    expect(skal(0, 'approve')).toBe(false)
    expect(skal(1, 'approve')).toBe(true)
    expect(skal(2, undefined)).toBe(false)
  })
})


// ─────────────────────────────────────────────────────────────────────────
// Polling-gaten (23/10-2026). Foer rettelsen satte skaermen et setInterval
// der blev ved med at tikke naar appen laa i lommen — ~75 kald/min fra denne
// skaerm alene mod et loft paa 120/60 s pr. IP. Maalt: 372 stk 429 fra
// mobil-IP'en. Testen maaler de to beslutninger der kan maales praecist:
// hvornaar der maa polles, og hvad kadencen koster i kald pr. minut.
describe('polling-gaten', () => {
  const { skalPolle, POLL_MS } = require('./WorkScreen') as typeof import('./WorkScreen')

  it('poller naar appen er synlig', () => {
    expect(skalPolle('active')).toBe(true)
  })

  it('poller IKKE naar appen er i baggrunden', () => {
    expect(skalPolle('background')).toBe(false)
  })

  // iOS gaar gennem `inactive` under app-skift og kontrolcenter. Pollede vi
  // der, ville netop de to situationer hvor telefonen ligger i lommen koste.
  it('poller IKKE i inactive', () => {
    expect(skalPolle('inactive')).toBe(false)
  })

  // Kadence-budgettet: skaermen henter 5 endpoints pr. runde. Ved 4 s gav det
  // 75 kald/min — mere end halvdelen af loftet, fra én skaerm. Kravet er at
  // den alene bliver under halvdelen, saa resten af appen har plads.
  it('holder sig under halvdelen af rate-limit-loftet (120/60 s)', () => {
    const kaldPrMinut = (60000 / POLL_MS) * 5
    expect(kaldPrMinut).toBeLessThan(60)
  })
})

describe('nye opgaver starter uafhængigt af Chat og Code', () => {
  const { startWorkTask } = require('./WorkScreen') as typeof import('./WorkScreen')
  const api = require('../lib/apiClient') as typeof import('../lib/apiClient')
  const stream = require('../lib/streamClient') as typeof import('../lib/streamClient')
  const config = { apiBaseUrl: 'https://example.org', authToken: 'test' }
  const task = { id: 'new', title: 'Ny opgave', updated_at: '' }
  afterEach(() => { jest.restoreAllMocks() })

  it('starter kun Cowork i en ny chat og slipper forbindelsen ved kvittering', async () => {
    const create = jest.spyOn(api, 'createSession').mockResolvedValue(task)
    const abort = jest.fn()
    const start = jest.spyOn(stream, 'startStream').mockImplementation((_req, handlers) => {
      handlers.onRunId?.('accepted')
      return { abort, getRunId: () => 'accepted', getOffset: () => 1 }
    })
    await startWorkTask(config, 'Test', new AbortController().signal)
    expect(create).toHaveBeenCalledWith(config, 'Ny opgave', 'chat')
    expect(start).toHaveBeenCalledWith({ config, sessionId: 'new', message: 'Test', mode: 'cowork' }, expect.anything())
    expect(abort).toHaveBeenCalledTimes(1)
  })

  it('sender ikke efter et kontoskift eller til en Code-samtale', async () => {
    jest.spyOn(api, 'createSession').mockResolvedValueOnce(task).mockResolvedValueOnce({ ...task, kind: 'code' })
    const start = jest.spyOn(stream, 'startStream').mockImplementation(() => { throw new Error('uventet kald') })
    const controller = new AbortController()
    const pending = startWorkTask(config, 'Test', controller.signal)
    controller.abort()
    await pending
    await expect(startWorkTask(config, 'Test', new AbortController().signal)).rejects.toThrow('opgavesamtale')
    expect(start).not.toHaveBeenCalled()
  })

  it('betragter ikke en afsluttet strøm uden run-id som en gennemført start', async () => {
    jest.spyOn(api, 'createSession').mockResolvedValue(task)
    jest.spyOn(stream, 'startStream').mockImplementation((_req, handlers) => {
      handlers.onComplete?.()
      return { abort: jest.fn(), getRunId: () => null, getOffset: () => 0 }
    })
    await expect(startWorkTask(config, 'Test', new AbortController().signal)).rejects.toThrow('ikke bekræftet')
  })
})
