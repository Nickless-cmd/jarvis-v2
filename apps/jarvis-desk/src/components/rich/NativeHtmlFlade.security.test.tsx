import { render, screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { HtmlFlade } from './NativeHtmlFlade'

it('does not render a navigable HTML document and shows an unavailable state', () => {
  const html = '<script>location.href="https://outside.invalid/?private=sentinel"</script>'
  const { container } = render(<HtmlFlade spec={{ title: 'Rapport', html }} />)
  expect(container.querySelector('iframe')).toBeNull()
  expect(container.textContent).not.toContain('sentinel')
  expect(screen.getByRole('status').textContent).toContain('HTML-fladen er midlertidigt utilgængelig')
  expect(screen.getByText('Rapport')).toBeTruthy()
})

it('reports render failure rather than a mounted HTML surface', async () => {
  const { waitFor } = await import('@testing-library/react')
  const { vi } = await import('vitest')
  const { NativeRichBlock } = await import('./NativeRichBlock')
  const { RenderAckContext } = await import('../../lib/renderAckContext')
  const { RenderAckCoordinator } = await import('../../lib/renderAck')
  const code = JSON.stringify({ type: 'html', title: 'Rapport', html: '<p>Private</p>' })
  const send = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  const coordinator = new RenderAckCoordinator('http://t', 'token', 'session', send, () => 0, 'turn')
  coordinator.offer({ type: 'flade_ack_offer', session_id: 'session', run_id: 'run', connection_id: 'conn', surface_id: 'surface', revision: 1, nonce: 'nonce', block_index: 0, start: 0, end: code.length })
  render(<RenderAckContext.Provider value={coordinator}><NativeRichBlock code={code} renderSource={{ turn: 'turn', blockIndex: 0, start: 0, end: code.length }} /></RenderAckContext.Provider>)
  await waitFor(() => expect(send).toHaveBeenCalledTimes(1))
  expect(JSON.parse(String(send.mock.calls[0]![1]!.body)).outcome).toBe('render_failed')
})
