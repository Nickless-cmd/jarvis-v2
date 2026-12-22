/**
 * Den ventende aktive linje (22/12-2026): står den sidste syntese stille og er der ingen runde efter den, mens turen
 * kører, vises en generisk aktiv linje indtil den rigtige runde afløser den. Se kommentaren i `Arbejdsforloeb`.
 */
import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../../hooks/useSettings', () => ({
  useSettings: () => ({ settings: { apiBaseUrl: 'https://api.srvlab.dk', authToken: 't' } }),
}))

import { Arbejdsforloeb } from './Arbejdsforloeb'
import type { ContentBlock } from '../../lib/sseProtocol'

const kald = (id: string, key: string) => ({ type: 'tool_use', id, name: 'read_file', input: { path: 'a.py' }, status: 'done', roundKey: key, roundComplete: true }) as unknown as ContentBlock
const syntese = (tekst: string): ContentBlock => ({ type: 'text', text: tekst, phase: 'commentary' })
const nyKald = (id: string, key: string) => ({ type: 'tool_use', id, name: 'write_file', input: { path: 'b.py' }, status: 'running', roundKey: key }) as unknown as ContentBlock

const aktive = (c: HTMLElement) => c.querySelectorAll('.rv-arbejdsrunde[data-aktiv-runde]')

beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { vi.useRealTimers() })

function visning(blocks: ContentBlock[], ekstra: Partial<{ ventLinje: boolean; streaming: boolean }> = {}) {
  return <Arbejdsforloeb blocks={blocks} streaming={ekstra.streaming ?? true} ventLinje={ekstra.ventLinje ?? true}
    aktivLinje={false} aktivRundeKey={null} beskedId="b1" />
}
const stille = () => act(() => { vi.advanceTimersByTime(700) })

describe('Arbejdsforloeb — ventende aktiv linje', () => {
  it('viser en aktiv linje når den sidste syntese har stået stille, og ingen runde følger', () => {
    const v = render(visning([kald('t1', 'r1'), syntese('Nu skriver jeg filen.')]))
    expect(aktive(v.container).length).toBe(0)
    stille()
    expect(aktive(v.container).length).toBe(1)
  })

  it('viser linjen også når syntesen er det FØRSTE i turen (intet kald før den)', () => {
    const v = render(visning([syntese('Jeg slår det op nu.')]))
    stille()
    expect(aktive(v.container).length).toBe(1)
  })

  it('venter mens syntesen stadig vokser', () => {
    const v = render(visning([kald('t1', 'r1'), syntese('Nu skriver')]))
    act(() => { vi.advanceTimersByTime(400) })
    v.rerender(visning([kald('t1', 'r1'), syntese('Nu skriver jeg filen.')]))
    act(() => { vi.advanceTimersByTime(400) })
    expect(aktive(v.container).length).toBe(0)
    act(() => { vi.advanceTimersByTime(300) })
    expect(aktive(v.container).length).toBe(1)
  })

  it.each([
    ['ventLinje er slukket', { ventLinje: false }],
    ['turen er slut', { streaming: false }],
  ])('viser ingen linje når %s', (_navn, ekstra) => {
    const v = render(visning([kald('t1', 'r1'), syntese('Nu skriver jeg filen.')], ekstra))
    stille()
    expect(aktive(v.container).length).toBe(0)
  })

  it('afløses af den rigtige runde uden at gentage indgangsanimationen', () => {
    const v = render(visning([kald('t1', 'r1'), syntese('Nu skriver jeg filen.')]))
    stille()
    expect(aktive(v.container).length).toBe(1)
    v.rerender(<Arbejdsforloeb blocks={[kald('t1', 'r1'), syntese('Nu skriver jeg filen.'), nyKald('t2', 'r2')]} streaming ventLinje
      aktivLinje aktivRundeKey="r2" beskedId="b1" />)
    const linjer = aktive(v.container)
    expect(linjer.length).toBe(1)
    expect(linjer[0]!.hasAttribute('data-uden-indgang')).toBe(true)
    expect(v.container.querySelectorAll('.rv-arbejdsrunde').length).toBe(2)
  })

  it('en almindelig første aktiv runde (uden ventende linje før) får sin indgangsanimation', () => {
    const v = render(<Arbejdsforloeb blocks={[nyKald('t2', 'r2')]} streaming ventLinje aktivLinje aktivRundeKey="r2" beskedId="b1" />)
    const linjer = aktive(v.container)
    expect(linjer.length).toBe(1)
    expect(linjer[0]!.hasAttribute('data-uden-indgang')).toBe(false)
  })
})
