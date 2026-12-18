import { MessageChannel } from 'node:worker_threads'
import { act, cleanup, render, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { WidgetBlock, WidgetPrompt } from './WidgetBlock'

const html = `<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
</head><body>Widget</body></html>`
vi.mock('../../lib/api', () => ({
  fetchBlobWithAuth: async () => ({ size: html.length, text: async () => html }),
}))

afterEach(() => {
  cleanup()
  document.head.querySelector('meta[data-forgery-test]')?.remove()
})

it('row 64: rejects foreign source, wrong handshake token and replay with an active bridge', async () => {
  const meta = document.createElement('meta')
  meta.setAttribute('data-forgery-test', '')
  meta.httpEquiv = 'Content-Security-Policy'
  meta.content = "frame-src 'none'"
  document.head.append(meta)
  const prompts = vi.fn(() => ({ status: 'delivered' as const, retryable: false as const }))
  const config = { apiBaseUrl: 'https://api.test', authToken: 'test-token' }
  const view = render(<WidgetPrompt.Provider value={prompts}>
    <WidgetBlock block={{ attachment_id: 'a1' }} config={config} />
    <iframe title="foreign" />
  </WidgetPrompt.Provider>)
  const widget = await waitFor(() => {
    const frame = view.container.querySelector<HTMLIFrameElement>('iframe.rv-widget')
    expect(frame?.srcdoc).toContain('jarvis-bridge-init')
    return frame!
  })
  const foreign = view.getByTitle('foreign') as HTMLIFrameElement
  const token = /type: 'jarvis-bridge-init', token: ("[^"]+")/.exec(widget.srcdoc)
  expect(token).not.toBeNull()
  const expected = JSON.parse(token![1]!) as string
  const prompt = { type: 'jarvis-widget-prompt', tekst: 'test', maerke: '[fra widget]' }
  const channels = Array.from({ length: 4 }, () => new MessageChannel())
  const [wrongSource, wrongToken, valid, replay] = channels

  function handshake(source: Window, candidate: string, channel: MessageChannel) {
    act(() => window.dispatchEvent(new MessageEvent('message', {
      source,
      data: { type: 'jarvis-bridge-init', token: candidate },
      ports: [channel.port1 as unknown as MessagePort],
    })))
  }
  try {
    expect(widget.contentWindow).not.toBeNull()
    expect(foreign.contentWindow).not.toBeNull()
    expect(widget.contentWindow).not.toBe(foreign.contentWindow)
    handshake(foreign.contentWindow!, expected, wrongSource!)
    expect(wrongSource!.port1.onmessage).toBeNull()
    handshake(widget.contentWindow!, 'forged-token', wrongToken!)
    expect(wrongToken!.port1.onmessage).toBeNull()
    act(() => window.dispatchEvent(new MessageEvent('message', {
      source: widget.contentWindow, data: prompt,
    })))
    expect(prompts).not.toHaveBeenCalled()

    handshake(widget.contentWindow!, expected, valid!)
    expect(valid!.port1.onmessage).toBeTypeOf('function')
    handshake(widget.contentWindow!, expected, replay!)
    expect(replay!.port1.onmessage).toBeNull()
    valid!.port2.postMessage(prompt)
    await waitFor(() => expect(prompts).toHaveBeenCalledWith('[fra widget] test'))
    expect(prompts).toHaveBeenCalledTimes(1)
  } finally {
    for (const channel of channels) {
      channel.port1.close()
      channel.port2.close()
    }
  }
})
