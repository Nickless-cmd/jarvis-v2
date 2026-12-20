import { describe, expect, it } from 'vitest'
import { rendererCsp } from './rendererCsp'

describe('renderer CSP', () => {
  const connectOrigins = ['https://api.srvlab.dk', 'wss://api.srvlab.dk']

  it('allows Shiki WebAssembly without allowing arbitrary JavaScript eval in production', () => {
    const directives = rendererCsp({ development: false, connectOrigins })
    expect(directives).toContain("script-src 'self' 'wasm-unsafe-eval'")
    expect(directives.join('; ')).not.toContain("'unsafe-eval'")
    expect(directives).toContain("connect-src 'self' https://api.srvlab.dk wss://api.srvlab.dk")
  })

  it('lukker widget-scripts op med en nonce uden at aabne unsafe-inline', () => {
    // Maalt 15/10-2026: en srcdoc-iframe ARVER foraelderens policy, saa uden
    // noncen koerte widget'ens inline-script slet ikke i den pakkede app —
    // mens det koerte fint paa web-fladen. Noncen er svaret; `'unsafe-inline'`
    // er det fristende svar der aabner HELE rendereren.
    const directives = rendererCsp({ development: false, connectOrigins, widgetNonce: 'aB3+/x==' })
    expect(directives).toContain("script-src 'self' 'wasm-unsafe-eval' 'nonce-aB3+/x=='")
    // Praecist script-src og ikke hele listen: prod-CSP'en HAR `'unsafe-inline'`
    // i `style-src` med vilje — en bred soegning ville fejle paa den og se ud
    // som om noncen aabnede noget den ikke goer.
    const scriptSrc = directives.find((d) => d.startsWith('script-src'))
    expect(scriptSrc).not.toContain("'unsafe-inline'")
  })

  it('udelader nonce-direktivet naar der ikke er nogen nonce', () => {
    // En tom `'nonce-'` er en syntaksfejl der dropper HELE script-src — og saa
    // ville selv Shiki doe. Direktivet skal staa urørt.
    for (const nonce of [undefined, '']) {
      const directives = rendererCsp({ development: false, connectOrigins, widgetNonce: nonce })
      expect(directives).toContain("script-src 'self' 'wasm-unsafe-eval'")
      expect(directives.join('; ')).not.toContain('nonce-')
    }
  })

  it('saetter ALDRIG nonce i dev-grenen, hvor unsafe-inline stadig skal virke', () => {
    // I dev er Vite og Reacts egne inline-scripts baaret af `'unsafe-inline'`.
    // En nonce i samme direktiv ophaever den regel — og dev ville doe.
    const directives = rendererCsp({
      development: true,
      connectOrigins,
      widgetNonce: 'aB3+/x==',
    })
    expect(directives).toContain("script-src 'self' 'unsafe-inline' 'unsafe-eval' http://localhost:5174")
    expect(directives.join('; ')).not.toContain('nonce-')
  })

  it('keeps Vite development script and connection permissions', () => {
    const directives = rendererCsp({ development: true, connectOrigins })
    expect(directives).toContain("script-src 'self' 'unsafe-inline' 'unsafe-eval' http://localhost:5174")
    expect(directives.join('; ')).toContain('ws://localhost:5174')
  })

  it('tillader blob:-iframe og blob:-video i BEGGE grene — FilPreview', () => {
    // MAALT 27/10-2026 (Bjørn: «der er ikk noget øje? intet at klikke på?»):
    // FilPreview viser PDF som blob:-iframe og video som blob:-<video>.
    // Uden frame-src/media-src falder begge tilbage til default-src 'self',
    // og en blob:-URL er ikke 'self' — indholdet blokeres TAVST (blank
    // rude, ingen fejlbesked). En blob:-iframe arver forælderens policy,
    // så direktivet skal stå her — ikke kun på iframe'ens egen respons.
    for (const development of [false, true]) {
      const directives = rendererCsp({ development, connectOrigins })
      expect(directives).toContain("frame-src 'self' blob: https://www.youtube-nocookie.com")
      expect(directives).toContain("media-src 'self' blob:")
    }
  })
})

it('permits only the explicitly approved OSM tile origin for external map images', () => {
  for (const development of [false,true]) {
    const policy=rendererCsp({development,connectOrigins:[]})
    expect(policy.find(d=>d.startsWith('img-src'))).toBe("img-src 'self' data: blob: https://tile.openstreetmap.org")
    for (const directive of policy.filter(d=>!d.startsWith('img-src'))) expect(directive).not.toContain('tile.openstreetmap.org')
  }
})
