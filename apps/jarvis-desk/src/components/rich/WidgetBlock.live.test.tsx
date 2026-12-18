import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { WidgetBlock, WidgetBlockUnverified } from './WidgetBlock'
const callbacks = vi.hoisted(() => ({ opened: 0, abort: vi.fn() }))
vi.mock('../../lib/api', () => ({ fetchBlobWithAuth: async () => ({ size: 300, text: async () => '<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"widget-1","stale_efter_s":20}</script><p>Data</p>' }) }))
vi.mock('../../lib/widgetLive', async (original) => ({
  ...await original<typeof import('../../lib/widgetLive')>(),
  streamWidgetLive: () => { callbacks.opened++; return { abort: callbacks.abort } },
}))
afterEach(() => { cleanup(); callbacks.opened = 0 })

// Rækker 48/50/53: widgetBridgeVerified() er hårdkodet false (WidgetBlock.tsx:115).
// Den EKSPORTEREDE WidgetBlock monterer derfor ingen iframe og åbner ingen
// stream. Disse tests låser den nuværende, ærlige tilstand — ikke en levende bro.
it('the exported WidgetBlock mounts no iframe and opens no live stream', async () => {
  render(<WidgetBlock block={{ attachment_id: 'a1' }} config={{ apiBaseUrl: 'https://api.test', authToken: 'token' } as never} />)
  expect(screen.getByRole('status')).toHaveTextContent('midlertidigt utilgængelig')
  await new Promise((r) => setTimeout(r, 20))
  expect(document.querySelector('iframe')).toBeNull()
  expect(callbacks.opened).toBe(0)
})

it('a live-descriptor document is labeled stale permanently and never opens a stream while the bridge is unverified', async () => {
  const config = { apiBaseUrl: 'https://api.test', authToken: 'token' } as never
  render(<WidgetBlockUnverified block={{ attachment_id: 'a1' }} config={config} />)
  await waitFor(() => expect(document.querySelector('iframe')).toBeTruthy())
  expect(await screen.findByTestId('widget-live-stale')).toHaveTextContent('Data kan være forældede')
  expect(callbacks.opened).toBe(0)
})

it('logout (token cleared) removes the live document', async () => {
  const config = { apiBaseUrl: 'https://api.test', authToken: 'token' } as never
  const view = render(<WidgetBlockUnverified block={{ attachment_id: 'a1' }} config={config} />)
  await waitFor(() => expect(document.querySelector('iframe')).toBeTruthy())
  view.rerender(<WidgetBlockUnverified block={{ attachment_id: 'a1' }} config={{ apiBaseUrl: 'https://api.test', authToken: null } as never} />)
  expect(document.querySelector('iframe')).toBeNull()
  expect(screen.getByRole('status')).toHaveTextContent('ikke længere tilgængelig')
})
