import { render } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { WidgetBlock, WidgetPrompt } from './WidgetBlock'
const calls = vi.hoisted(() => ({ stream: vi.fn() }))
vi.mock('../../lib/api', () => ({ fetchBlobWithAuth: async () => ({ size: 100, text: async () => '<script type="application/json" id="jarvis-live">{"kilde":"system","instans":"widget-1","stale_efter_s":20}</script>' }) }))
vi.mock('../../lib/widgetLive', async (original) => ({ ...await original<typeof import('../../lib/widgetLive')>(), streamWidgetLive: calls.stream }))
it('does not open a live stream or accept prompts from a navigable iframe', async () => {
  const prompt = vi.fn()
  render(<WidgetPrompt.Provider value={prompt}><WidgetBlock block={{ attachment_id: 'a1' }} config={{ apiBaseUrl: 'https://api.test' } as never} /></WidgetPrompt.Provider>)
  expect(document.querySelector('iframe')).toBeNull()
  expect(calls.stream).not.toHaveBeenCalled()
  window.dispatchEvent(new MessageEvent('message', { source: window, data: { type: 'jarvis-widget-prompt', tekst: 'spoof', maerke: '[fra widget]' } }))
  expect(prompt).not.toHaveBeenCalled()
})
