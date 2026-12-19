import { describe, expect, it, vi } from 'vitest'
import { beskrivUdfald, kanonisk, normalisérUdfald, udførDeferredTool } from './fladeHandling'
import kontrakt from '../../../../tests/fixtures/flade_node_kontrakt.json'

describe('normalisérUdfald', () => {
  it('en tavs retur er IKKE succes — den er component_unavailable', () => {
    // Den vigtigste regel i filen. En provider der glemmer at svare må ikke
    // se ud som om nogen lyttede; ellers er udfaldet værre end ingen udfald.
    expect(normalisérUdfald(undefined)).toEqual({
      status: 'failed',
      kode: 'component_unavailable',
      besked: '',
      retryable: false,
    })
  })

  it('et tilfældigt tal fra en gammel provider bliver component_unavailable', () => {
    // `set.push(t)` returnerer et tal. En mock der gør det påstår intet om
    // produktionen, og må ikke læses som «delivered».
    expect(normalisérUdfald(3).status).toBe('failed')
  })

  it('delivered bevares', () => {
    expect(normalisérUdfald({ status: 'delivered' })).toEqual({ status: 'delivered', retryable: false })
  })

  it('ukendt fejlkode falder tilbage til tool_failed', () => {
    const u = normalisérUdfald({ status: 'failed', kode: 'noget-nyt' })
    expect(u).toEqual({ status: 'failed', kode: 'tool_failed', besked: '', retryable: false })
  })

  it('en kendt fejlkode bevares med sin besked', () => {
    const u = normalisérUdfald({ status: 'failed', kode: 'empty_action', besked: 'tom' })
    expect(u).toEqual({ status: 'failed', kode: 'empty_action', besked: 'tom', retryable: false })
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

  it('bruger serverens nodeidentitet i standardflowet uden pilot-actionId', async () => {
    const calls: Array<{ url: string; body: any }> = []
    const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: String(url), body: JSON.parse(String(init?.body)) })
      return new Response(JSON.stringify(calls.length === 1 ? {
        mode: 'standard', actions: [{ id: 'a'.repeat(64), tool: request.tool, arguments: request.arguments }],
      } : {
        status: 'delivered', result: { temperature: 12 }, address: request.address,
      }))
    })
    const result = await udførDeferredTool({ apiBaseUrl: 'https://api.test', authToken: 'token' }, request, { fetcher })
    expect(result).toMatchObject({ status: 'delivered', result: { temperature: 12 } })
    expect(calls[1]!.body.actionId).toBeUndefined()
    expect(calls[1]!.body.address.widgetInstanceId).toBe('a'.repeat(64))
  })

  const manifest = (args: unknown, ...ekstra: Array<Record<string, unknown>>) => ({ mode: 'standard',
    actions: [{ id: 'a'.repeat(64), tool: request.tool, arguments: args, sti: [], ordinal: 0 }, ...ekstra] })

  it.each(['legacy', undefined])('afviser manifest-tilstanden %s uden at kalde værktøjet', async (mode) => {
    const fetcher = vi.fn(async () => new Response(JSON.stringify({ id: 'a'.repeat(64), mode })))
    const udfald = await udførDeferredTool({ apiBaseUrl: 'https://api.test', authToken: 'token' }, request, { fetcher })
    expect(udfald).toMatchObject({ status: 'failed', kode: 'component_unavailable' })
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('matcher argumenter uafhængigt af nøgleorden', async () => {
    const args = { b: { d: 1, c: [2] }, a: 1 }
    const fetcher = vi.fn(async (url: RequestInfo | URL) => new Response(JSON.stringify(
      String(url).includes('/action-manifest') ? manifest({ a: 1, b: { c: [2], d: 1 } })
        : { status: 'delivered', result: 'ok', address: request.address })))
    const udfald = await udførDeferredTool({ apiBaseUrl: 'https://api.test', authToken: 'token' },
      { ...request, arguments: args }, { fetcher })
    expect(udfald.status).toBe('delivered')
  })

  it('vælger aldrig vilkårligt mellem identiske noder', async () => {
    const fetcher = vi.fn(async () => new Response(JSON.stringify(manifest(request.arguments,
      { id: 'b'.repeat(64), tool: request.tool, arguments: request.arguments, sti: [], ordinal: 1 }))))
    const udfald = await udførDeferredTool({ apiBaseUrl: 'https://api.test', authToken: 'token' }, request, { fetcher })
    expect(udfald).toMatchObject({ status: 'failed', kode: 'component_unavailable' })
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('kanoniserer præcis som serveren', () => {
    for (const vektor of kontrakt.kanonisk) expect(kanonisk(vektor.vaerdi)).toBe(vektor.tekst)
  })

  it('starter ny intention efter kendt afsluttet fejlkvittering', async () => {
    const ids: string[] = []
    const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      if (String(url).includes('/action-manifest')) return new Response(JSON.stringify({ id: 'e'.repeat(64), mode: 'pilot' }))
      ids.push(JSON.parse(String(init?.body)).actionId)
      return new Response(JSON.stringify({ status: 'failed', code: 'tool_failed', retryable: false, address: request.address }))
    })
    const config = { apiBaseUrl: 'https://api.test', authToken: 'token' }
    await udførDeferredTool(config, request, { fetcher })
    await udførDeferredTool(config, request, { fetcher })
    expect(ids[0]).not.toBe(ids[1])
  })

  it.each(['failed', 'delivered'])('frigør intention efter kendt %s-receipt', async (outcome) => {
    const ids: string[] = []
    const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      if (String(url).includes('/action-manifest')) return new Response(JSON.stringify({ id: 'f'.repeat(64), mode: 'pilot' }))
      ids.push(JSON.parse(String(init?.body)).actionId)
      return new Response(JSON.stringify({ status: 'recorded', outcome, retryable: false, address: request.address }))
    })
    const config = { apiBaseUrl: 'https://api.test', authToken: 'token' }
    await udførDeferredTool(config, request, { fetcher })
    await udførDeferredTool(config, request, { fetcher })
    expect(ids[0]).not.toBe(ids[1])
  })

  it('bevarer klientens revisionsnummer i pilotkaldet', async () => {
    const seen: any[] = []
    const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      seen.push(JSON.parse(String(init?.body)))
      if (String(url).includes('/action-manifest')) return new Response(JSON.stringify({ id: '1'.repeat(64), mode: 'pilot' }))
      return new Response(JSON.stringify({ status: 'delivered', result: 'ok', address: seen[1].address }))
    })
    await udførDeferredTool({ apiBaseUrl: 'https://api.test', authToken: 'token' },
      { ...request, address: { ...request.address, contentRevision: 7 } }, { fetcher })
    expect(seen[1].address.contentRevision).toBe(7)
  })

  it('bruger serverens stabile manifestidentitet til kaldet', async () => {
    const requests: Array<{ url: string; body: any }> = []
    const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      requests.push({ url: String(url), body: JSON.parse(String(init?.body)) })
      const payload = requests.length === 1 ? { id: 'a'.repeat(64), mode: 'pilot' }
        : { status: 'delivered', result: 'Visningen er begrænset.', address: request.address }
      return new Response(JSON.stringify(payload), { status: 200 })
    })
    await udførDeferredTool({ apiBaseUrl: 'https://api.test', authToken: 'token' }, request, { fetcher })
    expect(requests[0]!.url).toContain('/action-manifest')
    expect(requests[1]!.body.actionId).toMatch(/^[a-f0-9-]{36}$/)
    expect(requests[1]!.body.address.widgetInstanceId).toBe('a'.repeat(64))
  })

  it('genbruger serverens identitet efter tabt svar', async () => {
    const ids: string[] = []
    const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      if (String(url).includes('/action-manifest')) return new Response(JSON.stringify({ id: 'a'.repeat(64), mode: 'pilot' }))
      ids.push(JSON.parse(String(init?.body)).actionId)
      if (ids.length === 1) throw new Error('mistet svar')
      return new Response(JSON.stringify({ status: 'unknown', retryable: false, address: request.address }))
    })
    const config = { apiBaseUrl: 'https://api.test', authToken: 'token' }
    const first = await udførDeferredTool(config, request, { fetcher })
    const second = await udførDeferredTool(config, request, { fetcher })
    expect(ids).toHaveLength(2)
    expect(ids[0]).toMatch(/^[a-f0-9-]{36}$/)
    expect(ids[0]).toBe(ids[1])
    expect(first).toMatchObject({ status: 'failed', kode: 'outcome_unknown', retryable: false })
    expect(second).toMatchObject({ status: 'failed', kode: 'outcome_unknown', retryable: false })
  })

  it('et nyt tryk efter afsluttet svar får en ny intentionsnøgle', async () => {
    const ids: string[] = []
    const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      if (String(url).includes('/action-manifest')) return new Response(JSON.stringify({ id: 'b'.repeat(64), mode: 'pilot' }))
      ids.push(JSON.parse(String(init?.body)).actionId)
      return new Response(JSON.stringify({ status: 'delivered', result: 'Ingen sideopgaver.', address: request.address }))
    })
    const config = { apiBaseUrl: 'https://api.test', authToken: 'token' }
    await udførDeferredTool(config, request, { fetcher })
    await udførDeferredTool(config, request, { fetcher })
    expect(ids).toHaveLength(2)
    expect(ids[0]).not.toBe(ids[1])
  })

  it('samtidige dobbelttryk deler én forespørgsel', async () => {
    let release!: () => void
    const pending = new Promise<void>(resolve => { release = resolve })
    const fetcher = vi.fn(async (url: RequestInfo | URL) => {
      if (String(url).includes('/action-manifest')) { await pending; return new Response(JSON.stringify({ id: 'c'.repeat(64), mode: 'pilot' })) }
      return new Response(JSON.stringify({ status: 'delivered', result: 'Ingen sideopgaver.', address: request.address }))
    })
    const config = { apiBaseUrl: 'https://api.test', authToken: 'token' }
    const first = udførDeferredTool(config, request, { fetcher })
    const second = udførDeferredTool(config, request, { fetcher })
    release()
    await Promise.all([first, second])
    expect(fetcher.mock.calls.filter(([url]) => String(url).includes('deferred-turn'))).toHaveLength(1)
  })

  it('husker uafklaret intention efter genindlæsning af modulet', async () => {
    const ids: string[] = []
    const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      if (String(url).includes('/action-manifest')) return new Response(JSON.stringify({ id: 'd'.repeat(64), mode: 'pilot' }))
      ids.push(JSON.parse(String(init?.body)).actionId)
      if (ids.length === 1) throw new Error('mistet svar')
      return new Response(JSON.stringify({ status: 'recorded', retryable: false, address: request.address }))
    })
    const config = { apiBaseUrl: 'https://api.test', authToken: 'token' }
    await udførDeferredTool(config, request, { fetcher })
    vi.resetModules()
    const afterReload = await import('./fladeHandling')
    await afterReload.udførDeferredTool(config, request, { fetcher })
    expect(ids[0]).toBe(ids[1])
  })

  it('viser sikker fallback når manifestet mangler', async () => {
    const fetcher = vi.fn(async () => new Response('{}', { status: 403 }))
    const result = await udførDeferredTool({ apiBaseUrl: 'https://api.test', authToken: 'token' }, request, { fetcher })
    expect(result).toMatchObject({ status: 'failed', kode: 'component_unavailable', retryable: false })
    expect(fetcher).toHaveBeenCalledTimes(1)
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

describe('række 68: delivered er ikke verificeret', () => {
  it('en provider der påstår verified/ok/executed på delivered får det strippet', () => {
    const u = normalisérUdfald({ status: 'delivered', verified: true, outcome: 'verified', ok: true, executed: true })
    expect(u).toEqual({ status: 'delivered', retryable: false })
    expect(Object.keys(u).sort()).toEqual(['retryable', 'status'])
  })

  it('ingen tekst for delivered — og ingen fejltekst påstår udførelse/verifikation', () => {
    expect(beskrivUdfald({ status: 'delivered', retryable: false })).toBe('')
    const koder = ['component_unavailable', 'empty_action', 'tool_failed', 'invalid_tool_result', 'stale_revision', 'unknown_outcome', 'outcome_unknown'] as const
    for (const kode of koder) {
      const t = beskrivUdfald({ status: 'failed', kode, besked: '', retryable: false })
      expect(t).not.toMatch(/verificeret|bekræftet|lykkedes/i)
    }
  })
})
