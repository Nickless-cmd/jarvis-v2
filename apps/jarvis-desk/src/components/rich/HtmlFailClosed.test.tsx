import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import * as api from '../../lib/api'
import { WidgetBlock } from './WidgetBlock'
import { McpAppBlock } from './McpAppBlock'
import { NativeRichBlock } from './NativeRichBlock'
import { HtmlFlade } from './NativeHtmlFlade'
import { BlocksRenderer } from './BlocksRenderer'

// Scenarie 21: HTML-flader er fail-closed. Ingen vej må montere en iframe
// (hverken uden sandbox, med ugyldig sandbox eller med allow-same-origin) og
// ingen rå HTML må ende i DOM'en.
const config = { apiBaseUrl: 'https://api.test/', authToken: 'tok' } as never
const RAW = '<img src=x onerror="window.__pwned=1"><iframe src="https://evil.invalid"></iframe><script>1</script>'

function expectNoHtmlSurface(c: HTMLElement) {
  expect(c.querySelector('iframe')).toBeNull()
  expect(c.querySelector('[srcdoc],[srcDoc]')).toBeNull()
  expect(c.querySelector('script')).toBeNull()
  expect(c.querySelector('img')).toBeNull()
  expect(c.innerHTML).not.toContain('onerror')
  expect((window as unknown as Record<string, unknown>).__pwned).toBeUndefined()
}

describe('HTML fail-closed', () => {
  it('WidgetBlock henter ikke dokumentet og monterer ingen iframe', () => {
    const fetch = vi.spyOn(api, 'fetchBlobWithAuth')
    const v = render(<WidgetBlock block={{ attachment_id: 'a', filename: 'w.html' } as never} config={config} />)
    expectNoHtmlSurface(v.container)
    expect(fetch).not.toHaveBeenCalled()
    fetch.mockRestore()
  })

  it('HtmlFlade lægger aldrig rå HTML i DOM', () => {
    const v = render(<HtmlFlade spec={{ title: 't', html: RAW }} />)
    expectNoHtmlSurface(v.container)
  })

  it.each([
    ['uden sandbox', '<iframe src="https://evil.invalid"></iframe>'],
    ['sandbox tom', '<iframe sandbox="" src="https://evil.invalid"></iframe>'],
    ['sandbox allow-same-origin+scripts', '<iframe sandbox="allow-scripts allow-same-origin" srcdoc="x"></iframe>'],
    ['ugyldig sandbox-token', '<iframe sandbox="allow-everything"></iframe>'],
    ['rå script', RAW],
  ])('native html-blok (%s) monterer ingen iframe', (_n, html) => {
    const code = JSON.stringify({ type: 'html', title: 'R', html })
    const v = render(<NativeRichBlock code={code} />)
    expectNoHtmlSurface(v.container)
  })

  it('MCP-leveret HTML som file-blok monterer ingen iframe og henter intet', () => {
    const fetch = vi.spyOn(api, 'fetchBlobWithAuth')
    const v = render(<BlocksRenderer blocks={[{ type: 'file', attachment_id: 'a', filename: 'x.html', kilde: 'generated', mime_type: 'text/html;profile=mcp-app', mcp_app: { server: 's', tool: 't', arguments: {}, result: { html: RAW } } } as never]} density="compact" streaming={false} config={config} />)
    expectNoHtmlSurface(v.container)
    expect(fetch).not.toHaveBeenCalled()
    fetch.mockRestore()
  })

  it('McpAppBlock med html i result monterer ingen iframe', () => {
    const v = render(<McpAppBlock block={{ attachment_id: 'a', mcp_app: { server: 's', tool: 't', arguments: {}, result: { html: RAW } } } as never} config={config} />)
    expectNoHtmlSurface(v.container)
  })
})
