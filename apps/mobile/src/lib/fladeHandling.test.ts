import { beskrivUdfald, normalisérUdfald, kanonisk, udførDeferredTool } from './fladeHandling'
import kontrakt from '../../../../tests/fixtures/flade_node_kontrakt.json'

jest.mock('expo-secure-store', () => {
  const data = new Map<string, string>()
  return {
    getItemAsync: async (k: string) => data.get(k) ?? null,
    setItemAsync: async (k: string, v: string) => { data.set(k, v) },
    deleteItemAsync: async (k: string) => { data.delete(k) },
  }
})

// Samme kontrakt som desk (`apps/jarvis-desk/src/lib/fladeHandling.ts`). Filen
// er kopieret, så testen er også: driver de to fra hinanden, er det her det
// skal gøre ondt — ikke i en telefon et halvt år senere.
describe('normalisérUdfald', () => {
  it('en tavs retur er IKKE succes — den er component_unavailable', () => {
    expect(normalisérUdfald(undefined)).toEqual({
      status: 'failed',
      kode: 'component_unavailable',
      besked: '',
      retryable: false,
    })
  })

  it('et tilfældigt tal fra en gammel provider bliver component_unavailable', () => {
    expect(normalisérUdfald(3).status).toBe('failed')
  })

  it('delivered bevares', () => {
    expect(normalisérUdfald({ status: 'delivered' })).toEqual({ status: 'delivered', retryable: false })
  })

  it('ukendt fejlkode falder tilbage til tool_failed', () => {
    expect(normalisérUdfald({ status: 'failed', kode: 'noget-nyt' })).toEqual({
      status: 'failed',
      kode: 'tool_failed',
      besked: '',
      retryable: false,
    })
  })
})

describe('udførDeferredTool', () => {
  const request = {
    address: {
      accountId: 'owner-1', conversationId: 'chat-1', sourceMessageId: 'msg-1',
      widgetInstanceId: 'widget-1', contentRevision: 0,
    },
    tool: 'weather', arguments: { location: 'Svendborg' },
  }

  it('leverer resultatet tilbage til samme widget med ny revision', async () => {
    const fetcher = jest.fn(async (url: RequestInfo | URL) => new Response(JSON.stringify(
      String(url).includes('/action-manifest') ? {
        mode: 'standard', actions: [{ id: 'a'.repeat(64), tool: request.tool, arguments: request.arguments }],
      } : {
      status: 'delivered', retryable: false, result: { temperature: 12 },
      address: { ...request.address, contentRevision: 1 },
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    const result = await udførDeferredTool(
      { apiBaseUrl: 'https://api.test', authToken: 'token' }, request, { fetcher },
    )
    expect(result).toMatchObject({ status: 'delivered', result: { temperature: 12 } })
    expect(result.address.contentRevision).toBe(1)
  })

  it('bevarer tool-fejlens retryable-akse', async () => {
    const fetcher = jest.fn(async (url: RequestInfo | URL) => new Response(JSON.stringify(
      String(url).includes('/action-manifest') ? {
        mode: 'standard', actions: [{ id: 'b'.repeat(64), tool: request.tool, arguments: request.arguments }],
      } : {
      status: 'failed', code: 'tool_failed', message: 'netværk', retryable: true,
      address: request.address,
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    const result = await udførDeferredTool(
      { apiBaseUrl: 'https://api.test', authToken: 'token' }, request, { fetcher },
    )
    expect(result).toMatchObject({ status: 'failed', kode: 'tool_failed', retryable: true })
  })

  it('erstatter det lokale instans-id med serverens persistente node-id', async () => {
    const bodies: any[] = []
    const fetcher = jest.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      bodies.push(JSON.parse(String(init?.body)))
      return new Response(JSON.stringify(String(url).includes('/action-manifest') ? {
        mode: 'standard', actions: [{ id: 'c'.repeat(64), tool: request.tool, arguments: request.arguments }],
      } : { status: 'delivered', result: 'ok', address: request.address }))
    })
    await udførDeferredTool({ apiBaseUrl: 'https://api.test', authToken: 'token' }, request, { fetcher })
    expect(bodies[1].address.widgetInstanceId).toBe('c'.repeat(64))
  })
})

// id'et er ugennemsigtigt for klienten; serverens øvrige felter er fixturens.
const actions = kontrakt.actions.map((a, i) => ({ ...a, id: String(i).repeat(64) }))
describe('samme kontrakt som desk', () => {
  const config = { apiBaseUrl: 'https://api.test', authToken: 'token' }
  const adresse = { accountId: 'o', conversationId: 'c1', sourceMessageId: 'm1', widgetInstanceId: 'w', contentRevision: 0 }
  const koersel = () => {
    const bodies: any[] = []
    const fetcher = jest.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      if (String(url).includes('/action-manifest')) {
        return new Response(JSON.stringify({ mode: 'standard', actions }))
      }
      bodies.push(JSON.parse(String(init?.body)))
      return new Response(JSON.stringify({ status: 'delivered', result: 'ok', address: adresse }))
    })
    return { bodies, fetcher }
  }
  const action = actions[1]!
  const request = { address: adresse, tool: action.tool, arguments: { location: 'A', dage: 1 },
    node: { sti: action.sti, ordinal: action.ordinal } }

  it('kanoniserer præcis som serveren', () => {
    for (const vektor of kontrakt.kanonisk) expect(kanonisk(vektor.vaerdi)).toBe(vektor.tekst)
  })

  it('samtidige tryk på samme node deler ét kald', async () => {
    const { bodies, fetcher } = koersel()
    await Promise.all([udførDeferredTool(config, request, { fetcher }), udførDeferredTool(config, request, { fetcher })])
    expect(bodies).toHaveLength(1)
    expect(bodies[0].address.widgetInstanceId).toBe(action.id)
    expect(bodies[0].node).toBeUndefined()
  })

  it('to identiske flader uden ordinal er flertydige og kalder intet', async () => {
    const { bodies, fetcher } = koersel()
    const udfald = await udførDeferredTool(config, { ...request, node: { sti: action.sti } }, { fetcher })
    expect(udfald).toMatchObject({ status: 'failed', kode: 'component_unavailable' })
    expect(bodies).toHaveLength(0)
  })
})

describe('beskrivUdfald', () => {
  it('delivered siger intet — turen fortsætter af sig selv i tråden', () => {
    expect(beskrivUdfald({ status: 'delivered', retryable: false })).toBe('')
  })

  it('hver fejlkode har sin egen sætning', () => {
    const s = [
      beskrivUdfald({ status: 'failed', kode: 'component_unavailable', besked: '', retryable: false }),
      beskrivUdfald({ status: 'failed', kode: 'empty_action', besked: '', retryable: false }),
      beskrivUdfald({ status: 'failed', kode: 'tool_failed', besked: '', retryable: false }),
    ]
    expect(new Set(s).size).toBe(3)
    for (const x of s) expect(x.length).toBeGreaterThan(0)
  })
})
