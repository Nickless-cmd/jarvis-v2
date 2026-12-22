import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import * as api from '../../lib/api'
import { WidgetBlock } from './WidgetBlock'
import { McpAppBlock } from './McpAppBlock'
import { NativeRichBlock } from './NativeRichBlock'
import { HtmlFlade } from './NativeHtmlFlade'
import { BlocksRenderer } from './BlocksRenderer'

// HTML-fladen monterer kun et server-pakket dokument i en sandboxet srcdoc-iframe
// (`sandbox="allow-scripts"`, uden `allow-same-origin`) — rå HTML må aldrig i værtens DOM.
const config = { apiBaseUrl: 'https://api.test/', authToken: 'tok' } as never
const RAW = '<img src=x onerror="window.__pwned=1"><iframe src="https://evil.invalid"></iframe><script>1</script>'

function expectNoRawHtmlInHost(c: HTMLElement) {
  expect(c.querySelector('script')).toBeNull()
  expect(c.querySelector('img')).toBeNull()
  expect((window as unknown as Record<string, unknown>).__pwned).toBeUndefined()
}

describe('HTML sandbox', () => {
  it('WidgetBlock henter ikke dokumentet og monterer ingen iframe', () => {
    const fetch = vi.spyOn(api, 'fetchBlobWithAuth')
    const v = render(<WidgetBlock block={{ attachment_id: 'a', filename: 'w.html' } as never} config={config} />)
    expect(v.container.querySelector('iframe')).toBeNull()
    expect(fetch).not.toHaveBeenCalled()
    fetch.mockRestore()
  })

  it('HtmlFlade lægger aldrig rå HTML i værtens DOM — kun en sandboxet srcdoc-iframe', () => {
    const v = render(<HtmlFlade spec={{ title: 't', html: RAW }} />)
    expectNoRawHtmlInHost(v.container)
    const frame = v.container.querySelector('iframe')
    expect(frame).not.toBeNull()
    expect(frame!.getAttribute('sandbox')).toBe('allow-scripts')
  })

  it('native html-blok monterer en sandboxet iframe uden allow-same-origin', () => {
    const code = JSON.stringify({ type: 'html', title: 'R', html: '<p>tekst</p>' })
    const v = render(<NativeRichBlock code={code} />)
    const frame = v.container.querySelector('iframe')
    expect(frame).not.toBeNull()
    expect(frame!.getAttribute('sandbox')).toBe('allow-scripts')
  })

  it('MCP-leveret HTML som file-blok monterer ingen iframe og henter intet', () => {
    const fetch = vi.spyOn(api, 'fetchBlobWithAuth')
    const v = render(<BlocksRenderer blocks={[{ type: 'file', attachment_id: 'a', filename: 'x.html', kilde: 'generated', mime_type: 'text/html;profile=mcp-app', mcp_app: { server: 's', tool: 't', arguments: {}, result: { html: RAW } } } as never]} density="compact" streaming={false} config={config} />)
    expect(v.container.querySelector('iframe')).toBeNull()
    expect(fetch).not.toHaveBeenCalled()
    fetch.mockRestore()
  })

  it('McpAppBlock med html i result monterer ingen iframe', () => {
    const v = render(<McpAppBlock block={{ attachment_id: 'a', mcp_app: { server: 's', tool: 't', arguments: {}, result: { html: RAW } } } as never} config={config} />)
    expect(v.container.querySelector('iframe')).toBeNull()
  })
})
