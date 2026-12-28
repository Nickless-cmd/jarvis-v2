import { _nulstilMermaidCache, cachetMermaid, fjernDefektMermaid, hentMermaid, mermaidViewScope } from './mermaid'

const config = {
  apiBaseUrl: 'https://api.example.dk/',
  authToken: 'tok',
  localUserId: 'user-a',
}
const PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII='

function svar(ok: boolean, body: unknown, status = ok ? 200 : 422): Response {
  return { ok, status, json: async () => body } as Response
}

describe('hentMermaid', () => {
  beforeEach(() => _nulstilMermaidCache())

  it('henter PNG fra serveren og giver data-URI + mål', async () => {
    const fetchFn = jest.fn(async () =>
      svar(true, { png_base64: PNG, bredde: 1400, hoejde: 700 }),
    )
    const b = await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)
    expect(b).toEqual({
      uri: `data:image/png;base64,${PNG}`,
      bredde: 1400,
      hoejde: 700,
    })
    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('https://api.example.dk/api/mermaid/render')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer tok')
    expect(init.signal).toBeDefined()
  })

  it('cacher pr. kilde inden for samme konto/backend', async () => {
    const fetchFn = jest.fn(async () =>
      svar(true, { png_base64: PNG, bredde: 10, hoejde: 10 }),
    )
    await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)
    await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)
    expect(fetchFn).toHaveBeenCalledTimes(1)
  })

  it('cache krydser ikke konto eller backend', async () => {
    const fetchFn = jest.fn(async () =>
      svar(true, { png_base64: PNG, bredde: 10, hoejde: 10 }),
    )
    await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)
    await hentMermaid(
      { ...config, localUserId: 'user-b' },
      'flowchart TD\n A-->B',
      fetchFn as never,
    )
    await hentMermaid(
      { ...config, apiBaseUrl: 'https://other.example.dk/' },
      'flowchart TD\n A-->B',
      fetchFn as never,
    )
    expect(fetchFn).toHaveBeenCalledTimes(3)
  })

  it('transient fejl caches ikke permanent', async () => {
    const fetchFn = jest.fn()
      .mockResolvedValueOnce(svar(false, { detail: 'busy' }, 429))
      .mockResolvedValueOnce(svar(true, { png_base64: PNG, bredde: 10, hoejde: 10 }))
    expect(await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)).toBeNull()
    expect(await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)).not.toBeNull()
    expect(fetchFn).toHaveBeenCalledTimes(2)
  })

  it('deterministisk 422 negative-caches kort', async () => {
    const fetchFn = jest.fn(async () => svar(false, { detail: 'invalid' }, 422))
    expect(await hentMermaid(config, 'gantt\n title X', fetchFn as never)).toBeNull()
    expect(await hentMermaid(config, 'gantt\n title X', fetchFn as never)).toBeNull()
    expect(fetchFn).toHaveBeenCalledTimes(1)
  })

  it('afviser ikke-PNG og ugyldige mål', async () => {
    const fetchFn = jest.fn(async () =>
      svar(true, { png_base64: 'aGVsbG8=', bredde: 10, hoejde: 10 }),
    )
    expect(await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)).toBeNull()
  })

  it('view-scope skifter ved cache-reset på samme konto (genlogin)', () => {
    const foer = mermaidViewScope(config)
    expect(mermaidViewScope(config)).toBe(foer)
    _nulstilMermaidCache()
    expect(mermaidViewScope(config)).not.toBe(foer)
    expect(mermaidViewScope(null)).toBe('')
  })

  it('synkront transportkast lækker ikke singleflight-jobbet', async () => {
    let kald = 0
    const fetchFn = jest.fn(() => {
      kald += 1
      if (kald === 1) throw new Error('sync transport')
      return Promise.resolve(svar(true, { png_base64: PNG, bredde: 10, hoejde: 10 }))
    })
    expect(await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)).toBeNull()
    expect(await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)).not.toBeNull()
    expect(fetchFn).toHaveBeenCalledTimes(2)
  })

  it('view-scope skifter ved tokenfornyelse på samme konto', () => {
    expect(mermaidViewScope({ ...config, authToken: 'tok-ny' })).not.toBe(mermaidViewScope(config))
  })

  it('gammel completion efter reset genbefolker ikke cache', async () => {
    let resolveFetch: ((value: Response) => void) | undefined
    const fetchFn = jest.fn(() => new Promise<Response>((resolve) => {
      resolveFetch = resolve
    }))
    const pending = hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)
    _nulstilMermaidCache()
    resolveFetch?.(svar(true, { png_base64: PNG, bredde: 10, hoejde: 10 }))
    await pending
    const second = jest.fn(async () =>
      svar(true, { png_base64: PNG, bredde: 10, hoejde: 10 }),
    )
    await hentMermaid(config, 'flowchart TD\n A-->B', second as never)
    expect(second).toHaveBeenCalledTimes(1)
  })

  it('tokenfornyelse mens kald venter genbruger ikke igangvaerende kald', async () => {
    let loesFoerste: ((v: Response) => void) | undefined
    let kald = 0
    const fetchFn = jest.fn(() => {
      kald += 1
      if (kald === 1) return new Promise<Response>((r) => { loesFoerste = r })
      return Promise.resolve(svar(true, { png_base64: PNG, bredde: 10, hoejde: 10 }))
    })
    const foerste = hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)
    const anden = hentMermaid({ ...config, authToken: 'tok-ny' }, 'flowchart TD\n A-->B', fetchFn as never)
    expect(fetchFn).toHaveBeenCalledTimes(2)
    loesFoerste?.(svar(false, { detail: 'expired' }, 401))
    expect(await foerste).toBeNull()
    expect(await anden).not.toBeNull()
  })

  it('sen defekt-fejl fra konto A rører ikke konto B cache eller hentning', async () => {
    const kode = 'flowchart TD\n A-->B'
    const fetchFn = jest.fn(async () =>
      svar(true, { png_base64: PNG, bredde: 10, hoejde: 10 }),
    )
    const billedeA = await hentMermaid(config, kode, fetchFn as never)
    const configB = { ...config, localUserId: 'user-b' }
    const billedeB = await hentMermaid(configB, kode, fetchFn as never)
    expect(billedeA).not.toBeNull()
    expect(billedeB).not.toBeNull()
    // Gemt onError fra A lander efter skift til B: ingen scopeskrift,
    // B's færdige billede (samme uri, andet objekt) bliver stående.
    fjernDefektMermaid(config, kode, billedeA!)
    expect(cachetMermaid(configB, kode)).toBe(billedeB)
    expect(fetchFn).toHaveBeenCalledTimes(2)
  })

  it('sen defekt-fejl fra konto A afbryder ikke konto B igangværende hentning', async () => {
    const kode = 'flowchart TD\n A-->B'
    const fetchA = jest.fn(async () =>
      svar(true, { png_base64: PNG, bredde: 10, hoejde: 10 }),
    )
    const billedeA = await hentMermaid(config, kode, fetchA as never)
    const configB = { ...config, localUserId: 'user-b' }
    let loesB: ((v: Response) => void) | undefined
    let signalB: AbortSignal | undefined
    const fetchB = jest.fn((_url: string, init: RequestInit) => {
      signalB = init.signal as AbortSignal
      return new Promise<Response>((r) => { loesB = r })
    })
    const pendingB = hentMermaid(configB, kode, fetchB as never)
    fjernDefektMermaid(config, kode, billedeA!)
    expect(signalB?.aborted).toBe(false)
    loesB?.(svar(true, { png_base64: PNG, bredde: 10, hoejde: 10 }))
    expect(await pendingB).not.toBeNull()
    expect(cachetMermaid(configB, kode)).not.toBeUndefined()
  })
})
