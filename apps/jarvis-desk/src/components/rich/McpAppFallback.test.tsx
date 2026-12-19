import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import * as api from '../../lib/api'
import { McpAppBlock } from './McpAppBlock'
import { BlocksRenderer } from './BlocksRenderer'

const config = { apiBaseUrl: 'https://api.example/', authToken: 't' }
const descriptor = { server: 's', tool: 't', arguments: { secret: 'sentinel' }, result: { secret: 'sentinel' } }  // noqa: literal-credential
const unavailable = /MCP App er midlertidigt utilgængelig/

describe('MCP App sikker fallback', () => {
  it('henter ikke dokumentet og opretter ingen iframe eller bro', () => {
    const fetch = vi.spyOn(api, 'fetchBlobWithAuth')
    const view = render(<McpAppBlock block={{ attachment_id: 'a', mcp_app: descriptor } as never} config={config} />)
    expect(screen.getByText(unavailable)).toBeInTheDocument()
    expect(fetch).not.toHaveBeenCalled()
    expect(view.container.querySelector('iframe')).toBeNull()
    expect(view.container.textContent).not.toContain('sentinel')
    fetch.mockRestore()
  })

  it.each([
    ['descriptor', { mime_type: 'text/html', mcp_app: descriptor }],
    ['mime uden descriptor', { mime_type: 'text/html;profile=mcp-app' }],
    ['mime uden config', { mime_type: 'text/html;profile=mcp-app' }],
  ])('omgår ikke fallback via %s', (name, fields) => {
    const fetch = vi.spyOn(api, 'fetchBlobWithAuth')
    const view = render(<BlocksRenderer blocks={[{ type: 'file', attachment_id: 'a', filename: 'app.html', kilde: 'generated', ...fields } as never]} density="compact" streaming={false} config={name === 'mime uden config' ? undefined : config} />)
    expect(screen.getByText(unavailable)).toBeInTheDocument()
    expect(fetch).not.toHaveBeenCalled()
    expect(view.container.querySelector('iframe')).toBeNull()
    fetch.mockRestore()
  })
})
