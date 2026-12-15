import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { WidgetBlock } from './WidgetBlock'
const callbacks = vi.hoisted(() => ({ frame: null as null | ((r: unknown) => void), status: null as null | ((s: string) => void), abort: vi.fn() }))
vi.mock('../../lib/api', () => ({ fetchBlobWithAuth: async () => ({ size: 300, text: async () => '<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"widget-1","stale_efter_s":20}</script><p>Data</p>' }) }))
vi.mock('../../lib/widgetLive', async (original) => ({
  ...await original<typeof import('../../lib/widgetLive')>(),
  streamWidgetLive: (_config: unknown, _source: string, _instance: string, frame: (r: unknown) => void, status: (s: string) => void) => {
    callbacks.frame = frame; callbacks.status = status
    return { abort: callbacks.abort }
  },
}))
afterEach(() => { cleanup(); vi.useRealTimers() })
it('shows disconnected and silent live data as stale without remounting the document', async () => {
  const config = { apiBaseUrl: 'https://api.test' } as never
  render(<WidgetBlock block={{ attachment_id: 'a1' }} config={config} />)
  await waitFor(() => expect(callbacks.frame).toBeTypeOf('function'))
  const frame = document.querySelector('iframe')
  act(() => callbacks.status?.('afbrudt'))
  expect(screen.getByTestId('widget-live-stale')).toHaveTextContent('Data kan være forældede')
  act(() => callbacks.status?.('forbundet'))
  expect(screen.getByTestId('widget-live-stale')).toBeTruthy()
  vi.useFakeTimers()
  act(() => callbacks.frame?.({ kilde: 'system', epoch: 'boot', revision: 1, data: {} }))
  expect(screen.queryByTestId('widget-live-stale')).toBeNull()
  act(() => vi.advanceTimersByTime(20_001))
  expect(screen.getByTestId('widget-live-stale')).toBeTruthy()
  act(() => callbacks.frame?.({ kilde: 'system', epoch: 'boot', revision: 1, type: 'heartbeat' }))
  expect(screen.queryByTestId('widget-live-stale')).toBeNull()
  expect(document.querySelector('iframe')).toBe(frame)
  cleanup()
  expect(callbacks.abort).toHaveBeenCalledOnce()
})
it('removes the live document on revocation and on logout', async () => {
  const config = { apiBaseUrl: 'https://api.test', authToken: 'token' } as never
  const view = render(<WidgetBlock block={{ attachment_id: 'a1' }} config={config} />)
  await waitFor(() => expect(document.querySelector('iframe')).toBeTruthy())
  act(() => callbacks.status?.('revoked'))
  expect(document.querySelector('iframe')).toBeNull()
  cleanup()
  const second = render(<WidgetBlock block={{ attachment_id: 'a1' }} config={config} />)
  await waitFor(() => expect(document.querySelector('iframe')).toBeTruthy())
  second.rerender(<WidgetBlock block={{ attachment_id: 'a1' }} config={{ apiBaseUrl: 'https://api.test', authToken: null } as never} />)
  expect(document.querySelector('iframe')).toBeNull()
  view.unmount()
})
