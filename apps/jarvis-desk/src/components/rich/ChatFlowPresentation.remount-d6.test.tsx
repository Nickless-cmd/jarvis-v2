/**
 * Acceptkrav 37 (stabile komponentreferencer) — React-remount af flade-DOM.
 * blokId/React-key-stabilitet er målt i lib/blokIdentitet.d3.test.ts; her måles
 * det bagved: at React faktisk BEVARER de samme DOM-noder (ingen unmount/mount)
 * når blokke streames ind, flyttes og identiske blokke står side om side.
 */
import { describe, expect, it, vi } from 'vitest'
import { render } from '@testing-library/react'
import { ChatFlowPresentation } from './ChatFlowPresentation'
import type { ContentBlock } from '../../lib/sseProtocol'

vi.mock('../../hooks/useSettings', () => ({
  useSettings: () => ({ settings: { apiBaseUrl: 'https://api.srvlab.dk', authToken: 't' } }),
}))


const FLADE = (titel: string) =>
  '```jarvis-ui\n' + JSON.stringify({ type: 'callout', title: titel, body: 'UIPROBE-' + titel, tone: 'info' }) + '\n```'

const tekst = (blokId: string, text: string): ContentBlock =>
  ({ type: 'text', text, phase: 'final_answer', blokId }) as ContentBlock

const common = {
  mode: 'living' as const,
  density: 'compact' as const,
  workingStep: null,
  rundeEtiketter: {},
  tankeResumeer: {},
  tokens: 0,
  config: {} as never,
  streaming: false,
  status: 'done' as const,
  finalAnswerStarted: true,
}

/** Mutationsobserver: hver node React river ud af dokumentet (= unmount/remount) havner her. */
function iagttag(container: HTMLElement) {
  const fjernet: Node[] = []
  const obs = new MutationObserver((rs) => rs.forEach((r) => r.removedNodes.forEach((n) => fjernet.push(n))))
  obs.observe(container, { childList: true, subtree: true })
  return {
    fjernet,
    stop: () => { obs.takeRecords().forEach((r) => r.removedNodes.forEach((n) => fjernet.push(n))); obs.disconnect() },
  }
}

const gruppe = (c: HTMLElement, id: string) => c.querySelector(`[data-gruppe="${id}"]`) as HTMLElement | null
const flade = (c: HTMLElement, titel: string) =>
  Array.from(c.querySelectorAll('aside.native-rich')).find((e) => (e.textContent ?? '').includes('UIPROBE-' + titel)) as HTMLElement | null
const blevFjernet = (fjernet: Node[], node: Node) => fjernet.some((n) => n === node || n.contains(node))

describe('flade-DOM remountes ikke (37)', () => {
  it('streamvækst: nye blokke EFTER og et værktøjskald FORAN besvarelsen remounter ikke fladen', () => {
    const A = tekst('b-A', 'Før.\n' + FLADE('A') + '\nEfter.')
    const kald = { type: 'tool_use', id: 'k-1', name: 'bash', input: {}, status: 'done' } as ContentBlock
    const { container, rerender } = render(<ChatFlowPresentation {...common} blocks={[A]} />)
    const segment = gruppe(container, 'b-A')
    const aside = flade(container, 'A')
    expect(segment, 'segmentet er tegnet').toBeTruthy()
    expect(aside, 'fladen er tegnet').toBeTruthy()

    const o = iagttag(container)
    rerender(<ChatFlowPresentation {...common} blocks={[kald, A]} />)
    rerender(<ChatFlowPresentation {...common} blocks={[kald, A, tekst('b-D', 'Senere blok')]} />)
    rerender(<ChatFlowPresentation {...common} blocks={[kald, tekst('b-A', 'Før.\n' + FLADE('A') + '\nEfter, og mere.'), tekst('b-D', 'Senere blok')]} />)
    o.stop()

    expect(container.textContent).toContain('Senere blok')
    expect(container.textContent).toContain('og mere.')
    expect(gruppe(container, 'b-A')).toBe(segment)
    expect(flade(container, 'A')).toBe(aside)
    expect(blevFjernet(o.fjernet, aside!), 'fladen blev aldrig revet ud af DOM').toBe(false)
    expect(blevFjernet(o.fjernet, segment!), 'segmentet blev aldrig revet ud af DOM').toBe(false)
  })

  it('identiske blokke: at ændre den ene remounter ikke den anden', () => {
    const SAMME = 'Tallet er 42.\n' + FLADE('X')
    const a = tekst('b-1', SAMME)
    const b = tekst('b-2', SAMME)
    const { container, rerender } = render(<ChatFlowPresentation {...common} blocks={[a, b]} />)
    const [aside1, aside2] = Array.from(container.querySelectorAll('aside.native-rich')) as HTMLElement[]
    expect(aside1).toBeTruthy()
    expect(aside2).toBeTruthy()
    expect(aside1).not.toBe(aside2)

    const o = iagttag(container)
    rerender(<ChatFlowPresentation {...common} blocks={[a, tekst('b-2', SAMME + '\nMere.')]} />)
    o.stop()

    expect((container.querySelectorAll('aside.native-rich')[0])).toBe(aside1)
    expect(blevFjernet(o.fjernet, aside1!)).toBe(false)
    expect(container.textContent).toContain('Mere.')
  })

  it('omordning INDEN FOR samme besvarelsessegment bevarer fladens DOM-reference', () => {
    const a = tekst('b-1', 'En.\n' + FLADE('P'))
    const b = tekst('b-2', 'To.\n' + FLADE('Q'))
    const { container, rerender } = render(<ChatFlowPresentation {...common} blocks={[a, b]} />)
    const p = flade(container, 'P')
    const q = flade(container, 'Q')
    expect(p).toBeTruthy()
    expect(q).toBeTruthy()
    rerender(<ChatFlowPresentation {...common} blocks={[b, a]} />)
    expect(flade(container, 'P')).toBe(p)
    expect(flade(container, 'Q')).toBe(q)
    expect(container.textContent!.indexOf('UIPROBE-Q')).toBeLessThan(container.textContent!.indexOf('UIPROBE-P'))
  })
})

describe('streamafslutning (33 og 37)', () => {
  it('bevarer UTF-8-prosa, fladens DOM-reference og fokus ved message_stop', async () => {
    const { initialStreamState, streamReducer, liveBlokke } = await import('../../lib/streamReducer')
    const prosa = 'Før: æøå 🙂.  \n\n\nEfter:\t日本.  '
    const kort = '```jarvis-ui\n' + JSON.stringify({ type: 'control', title: 'Tid', fields: [{ kind: 'slider', bind: 'timer', label: 'Timer', min: 1, max: 24, step: 1, value: 8 }] }) + '\n```'
    const samlet = prosa + '\n\n' + kort
    let state = streamReducer(initialStreamState(), { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '', phase: 'final_answer' } })
    for (const text of [prosa.slice(0, 7), prosa.slice(7), '\n\n', kort]) {
      state = streamReducer(state, { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text } })
    }
    const view = render(<ChatFlowPresentation {...common} streaming status="working" blocks={liveBlokke(state)} />)
    const slider = await view.findByRole('slider', { name: /Timer/ }, { timeout: 4000 })
    slider.focus()
    expect(slider).toHaveFocus()
    // Fladens status-linje («Revisionshistorik er midlertidigt utilgængelig»)
    // er flade-chrome, ikke prosa — den sættes asynkront af revisionseffekten.
    const prose = () => Array.from(view.container.querySelectorAll('.chat-flow-answer p:not([role="status"])')).map(p => p.textContent)
    const before = prose()
    expect(before.join('')).toContain('Før: æøå 🙂.')
    state = streamReducer(state, { type: 'content_block_stop', index: 0 })
    state = streamReducer(state, { type: 'message_stop' })
    expect(state.status).toBe('done')
    const block = state.blocks[0]
    expect(block?.type).toBe('text')
    if (!block || block.type !== 'text') throw new Error('Tekstblokken mangler')
    expect(new TextEncoder().encode(block.text)).toEqual(new TextEncoder().encode(samlet))
    view.rerender(<ChatFlowPresentation {...common} blocks={liveBlokke(state)} />)
    expect(prose()).toEqual(before)
    expect(view.getByRole('slider', { name: /Timer/ })).toBe(slider)
    expect(slider).toHaveFocus()
  })
})
