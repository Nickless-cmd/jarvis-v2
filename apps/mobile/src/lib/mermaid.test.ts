import { _nulstilMermaidCache, hentMermaid } from './mermaid'

const config = { apiBaseUrl: 'https://api.example.dk/', authToken: 'tok' }

function svar(ok: boolean, body: unknown): Response {
  return { ok, json: async () => body } as Response
}

describe('hentMermaid', () => {
  beforeEach(() => _nulstilMermaidCache())

  it('henter PNG fra serveren og giver data-URI + mål', async () => {
    const fetchFn = jest.fn(async () =>
      svar(true, { png_base64: 'aGVsbG8=', bredde: 1400, hoejde: 700 }),
    )
    const b = await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)
    expect(b).toEqual({
      uri: 'data:image/png;base64,aGVsbG8=',
      bredde: 1400,
      hoejde: 700,
    })
    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('https://api.example.dk/api/mermaid/render')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer tok')
  })

  it('cacher pr. kilde — samme diagram rendres én gang', async () => {
    const fetchFn = jest.fn(async () =>
      svar(true, { png_base64: 'aGVsbG8=', bredde: 10, hoejde: 10 }),
    )
    await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)
    await hentMermaid(config, 'flowchart TD\n A-->B', fetchFn as never)
    expect(fetchFn).toHaveBeenCalledTimes(1)
  })

  it('fejl giver null (kodeblok-fallback), aldrig et kast', async () => {
    const afvist = jest.fn(async () => svar(false, { detail: 'nej' }))
    expect(await hentMermaid(config, 'gantt\n title X', afvist as never)).toBeNull()
    const netvaerk = jest.fn(async () => {
      throw new Error('offline')
    })
    expect(await hentMermaid(config, 'flowchart TD\n C-->D', netvaerk as never)).toBeNull()
  })
})
