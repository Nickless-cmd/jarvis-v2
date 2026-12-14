import { describe, it, expect } from 'vitest'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MarkdownRenderer } from './MarkdownRenderer'
import { SettingsProvider } from '../../contexts/SettingsContext'

/**
 * Code Mode: dokument-global AST.
 *
 * Fodnoternes identitet, nummerering, referencer og definitioner er
 * dokument-globale egenskaber. Præsentationsblokken er en visningsegenskab.
 * Testene her måler BEGGE dele i samme forløb — semantik OG DOM-kontinuitet —
 * fordi den tidligere blok-opdelte vej kunne give det ene uden det andet.
 */
const wrap = (ui: ReactElement) => <SettingsProvider>{ui}</SettingsProvider>

const alleIds = (el: HTMLElement) => [...el.querySelectorAll('[id]')].map((e) => e.id)
const dubletter = (el: HTMLElement) => {
  const a = alleIds(el)
  return [...new Set(a.filter((x, i) => a.indexOf(x) !== i))]
}
const supTal = (el: HTMLElement) =>
  [...el.querySelectorAll('sup')].map((s) => s.textContent?.trim())
const norm = (h: string) => h.replace(/>\s+</g, '><').replace(/\s+/g, ' ').trim()

const TO_NOTER = `Første afsnit[^1].

Andet afsnit[^1] igen.

Tredje afsnit[^2].

[^1]: Note en.

[^2]: Note to.`

describe('Code Mode — dokument-global fodnote-semantik', () => {
  it('nummererer globalt, tåler gentagne referencer og flere noter', () => {
    const { container } = render(wrap(<MarkdownRenderer text={TO_NOTER} streaming={false} bevarBlokke />))
    // Referencerne: to til note 1, én til note 2 — nummereringen er global.
    expect(supTal(container).slice(0, 3)).toEqual(['1', '1', '2'])
    // Præcis ÉN sektion, placeret sidst som ved hel-parse.
    expect(container.querySelectorAll('section[data-footnotes]')).toHaveLength(1)
    expect(container.lastElementChild?.tagName.toLowerCase()).toBe('section')
    // Ingen tabte definitioner.
    expect(container.querySelectorAll('section[data-footnotes] li')).toHaveLength(2)
    expect(container.textContent).toContain('Note en.')
    expect(container.textContent).toContain('Note to.')
    // Fuldstændige id-attributter: unikke, og hvert notemål findes.
    expect(dubletter(container)).toEqual([])
    expect(alleIds(container)).toContain('user-content-fn-1')
    expect(alleIds(container)).toContain('user-content-fn-2')
    expect(alleIds(container).filter((x) => x === 'footnote-label')).toHaveLength(1)
    // Backreferences findes i noterne.
    expect(container.textContent).toContain('↩')
  })

  it('sent ankommende definition bevarer DOM-identitet og giver korrekt sektion', () => {
    const foer = 'Første afsnit med reference[^1].\n\nAndet afsnit uden note.\n\nTredje afsnit.'
    const efter = `${foer}\n\n[^1]: Selve noteteksten.`

    const { container, rerender } = render(
      wrap(<MarkdownRenderer text={foer} streaming hale bevarBlokke />),
    )
    const pFoer = Array.from(container.querySelectorAll('p'))
    expect(pFoer).toHaveLength(3)
    expect(container.querySelector('section[data-footnotes]')).toBeNull()

    rerender(wrap(<MarkdownRenderer text={efter} streaming={false} hale={false} bevarBlokke />))

    const find = (txt: string) =>
      Array.from(container.querySelectorAll('p')).find((x) => x.textContent?.startsWith(txt))
    // Kontinuitet: ALLE tre paragraffer er de samme DOM-noder som før.
    expect(find('Første afsnit')).toBe(pFoer[0])
    expect(find('Andet afsnit')).toBe(pFoer[1])
    expect(find('Tredje afsnit')).toBe(pFoer[2])
    // Semantik: referencen er nu en rigtig fodnote, noten findes, sektionen er sidst.
    expect(supTal(container)[0]).toBe('1')
    expect(container.textContent).toContain('Selve noteteksten.')
    expect(container.querySelectorAll('section[data-footnotes]')).toHaveLength(1)
    expect(container.lastElementChild?.tagName.toLowerCase()).toBe('section')
    expect(dubletter(container)).toEqual([])
  })

  it('en paragraf der vokser beholder sin DOM-node', () => {
    const foer = 'Første afsnit.\n\nAndet afsnit.'
    const efter = 'Første afsnit vokser med mere tekst her.\n\nAndet afsnit.'
    const { container, rerender } = render(wrap(<MarkdownRenderer text={foer} streaming hale bevarBlokke />))
    const [p1, p2] = Array.from(container.querySelectorAll('p'))
    rerender(wrap(<MarkdownRenderer text={efter} streaming hale bevarBlokke />))
    const [q1, q2] = Array.from(container.querySelectorAll('p'))
    expect(q1).toBe(p1)
    expect(q2).toBe(p2)
    expect(q1!.textContent).toContain('vokser med mere tekst')
  })

  it('to paragraffer med identisk indhold får hver sin node', () => {
    const to = 'Ens tekst.\n\nEns tekst.'
    const { container, rerender } = render(wrap(<MarkdownRenderer text={to} streaming hale bevarBlokke />))
    const [a, b] = Array.from(container.querySelectorAll('p'))
    expect(a).not.toBe(b)
    expect(a!.textContent).toBe(b!.textContent)
    rerender(wrap(<MarkdownRenderer text={`${to}\n\nTredje.`} streaming hale bevarBlokke />))
    const [a2, b2] = Array.from(container.querySelectorAll('p'))
    expect(a2).toBe(a)
    expect(b2).toBe(b)
  })

  it('giver samme DOM som hel-parse — Markdown-semantikken er uændret', () => {
    const { container: hel } = render(wrap(<MarkdownRenderer text={TO_NOTER} streaming={false} />))
    const { container: gru } = render(wrap(<MarkdownRenderer text={TO_NOTER} streaming={false} bevarBlokke />))
    expect(norm(gru.innerHTML)).toBe(norm(hel.innerHTML))
  })

  it('bevarer fed etiket, tabel og kode i den globale vej', () => {
    const md = 'Intro. **Hvad det er:** noget.\n\n| k | v |\n|---|---|\n| a | 1 |\n\n```ts\nconst x = 1\n```'
    const { container } = render(wrap(<MarkdownRenderer text={md} streaming={false} bevarBlokke />))
    expect(container.querySelector('h2')).toBeNull()
    expect(container.querySelector('p > strong')?.textContent).toBe('Hvad det er:')
    expect(container.querySelectorAll('thead th')).toHaveLength(2)
    expect(container.querySelector('pre')).not.toBeNull()
  })
})
