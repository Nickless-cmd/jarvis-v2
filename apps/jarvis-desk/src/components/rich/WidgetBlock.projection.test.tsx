import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { WidgetBlock } from './WidgetBlock'

const snapshotHtml = `<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
</head><body><p>Frosset snapshot</p></body></html>`

const liveHtml = `<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
</head><body>
<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"w-53","stale_efter_s":20}</script>
<p>Levende visning</p>
</body></html>`

const fetchBlobSpy = vi.hoisted(() => vi.fn())
const streamSpy = vi.hoisted(() => vi.fn())

vi.mock('../../lib/api', () => ({
  fetchBlobWithAuth: (...args: unknown[]) => fetchBlobSpy(...args),
}))

vi.mock('../../lib/widgetLive', async (original) => ({
  ...await original<typeof import('../../lib/widgetLive')>(),
  streamWidgetLive: (...args: unknown[]) => {
    streamSpy(...args)
    return { abort: vi.fn() }
  },
}))

beforeEach(() => {
  fetchBlobSpy.mockReset()
  streamSpy.mockReset()
  const meta = document.createElement('meta')
  meta.setAttribute('data-row53-test', '')
  meta.httpEquiv = 'Content-Security-Policy'
  meta.content = 'frame-src blob:'
  document.head.append(meta)
})

afterEach(() => {
  cleanup()
  document.head.querySelector('meta[data-row53-test]')?.remove()
})

it('row 53: labels historical snapshot distinct from live projection and opens live stream only for live', async () => {
  fetchBlobSpy.mockImplementation(async (_cfg: unknown, path: string) => {
    const html = path.includes('snap') ? snapshotHtml : liveHtml
    return { size: html.length, text: async () => html }
  })

  const config = { apiBaseUrl: 'https://api.test', authToken: ['row53', 'test'].join('-') }
  render(
    <>
      <div data-testid="snap-wrap">
        <WidgetBlock block={{ attachment_id: 'snap-1', filename: 'snap.html' }} config={config} />
      </div>
      <div data-testid="live-wrap">
        <WidgetBlock block={{ attachment_id: 'live-1', filename: 'live.html' }} config={config} />
      </div>
    </>,
  )

  await waitFor(() => {
    const labels = screen.getAllByTestId('widget-projection-label')
    expect(labels).toHaveLength(2)
  })

  const snapWrap = screen.getByTestId('snap-wrap')
  const liveWrap = screen.getByTestId('live-wrap')

  const snapIframe = snapWrap.querySelector<HTMLIFrameElement>('iframe.rv-widget')!
  const liveIframe = liveWrap.querySelector<HTMLIFrameElement>('iframe.rv-widget')!
  expect(snapIframe.dataset.widgetProjection).toBe('snapshot')
  expect(liveIframe.dataset.widgetProjection).toBe('live')

  const snapLabel = snapWrap.querySelector('[data-testid="widget-projection-label"]')!
  const liveLabel = liveWrap.querySelector('[data-testid="widget-projection-label"]')!
  expect(snapLabel.textContent).toBe('Historisk snapshot')
  expect(snapLabel.getAttribute('data-widget-projection')).toBe('snapshot')
  expect(liveLabel.textContent).toBe('Live-projektion')
  expect(liveLabel.getAttribute('data-widget-projection')).toBe('live')

  await waitFor(() => expect(streamSpy).toHaveBeenCalledTimes(1))
  expect(streamSpy.mock.calls[0]?.[1]).toBe('system')
  expect(streamSpy.mock.calls[0]?.[2]).toBe('w-53')
})
