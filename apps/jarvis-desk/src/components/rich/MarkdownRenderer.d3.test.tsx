/**
 * Acceptkrav 19 (DOM-leddet) og 20 (ingen rå JSON for ugyldige native blokke).
 *
 * 19: samme tekst leveret i vilkårlige delta-stykker giver samme DOM som ét
 *     samlet render, og fladen bliver en flade (ikke kode).
 * 20: for HVER native fladetype (serverens _KENDTE_TYPER) og tre malformed
 *     varianter vises hverken rå JSON, en kodeboks eller et tomt svar —
 *     omkringliggende prosa bevares, og en stille note/placeholder står i stedet.
 */
import { describe, it, expect, afterEach } from 'vitest'
import { cleanup, render } from '@testing-library/react'
import { MarkdownRenderer } from './MarkdownRenderer'

afterEach(cleanup)

const NATIVE_TYPER = [
  'callout', 'stats', 'timeline', 'comparison', 'choices', 'tool', 'control',
  'scene', 'box', 'tabs', 'keyvalue', 'progress', 'quote', 'code', 'table',
  'chart', 'form', 'tree', 'diff', 'leverance-status', 'fil-diff',
  'maaling-over-tid', 'beslutningsvalg', 'location',
]

const omgiv = (blok: string) => `Før fladen.\n\n\`\`\`jarvis-ui\n${blok}\n\`\`\`\n\nEfter fladen.`

const VARIANTER: Array<[string, (t: string) => string]> = [
  ['afkortet JSON', (t) => `{"type":"${t}","title":"T","items":[{"label":"a"`],
  ['ugyldig JSON (komma/enkeltcitat)', (t) => `{"type":"${t}", 'title': 'T',}`],
  ['gyldig JSON med forkert form', (t) =>
    `{"type":"${t}","title":"T","columns":5,"rows":"nej","items":{"a":1},"series":null,"fields":7,"options":"x"}`],
]

/** Indhold og struktur uden pacerens animationsspor (ord-haler) og blank-mellemrum mellem tags. */
const normaliser = (html: string) => html
  .replace(/<span class="streaming-word-tail"[^>]*>([\s\S]*?)<\/span>/g, '$1')
  .replace(/>\s+</g, '><')
  .trim()

function maaleRaaJson(container: HTMLElement) {
  const tekst = container.textContent ?? ''
  return {
    tekst,
    harRaaJson: /\{\s*"type"|"columns"\s*:|"rows"\s*:|"items"\s*:|'title'\s*:/.test(tekst),
    harKodeboks: container.querySelector('pre') !== null,
  }
}

describe('malformed native blokke viser aldrig rå JSON (20)', () => {
  for (const [navn, lav] of VARIANTER) {
    for (const streaming of [false, true]) {
      it.each(NATIVE_TYPER)(`${navn}, streaming=${streaming}: %s`, (typ) => {
        const { container } = render(<MarkdownRenderer text={omgiv(lav(typ))} streaming={streaming} />)
        const m = maaleRaaJson(container)
        expect(m.harRaaJson, `rå JSON på skærmen: ${m.tekst.slice(0, 160)}`).toBe(false)
        expect(m.harKodeboks, 'blokken endte som kodeboks').toBe(false)
        expect(m.tekst).toContain('Før fladen.')
        // «Efter»-prosaen findes ikke altid midt i en åben stream, men skal i den færdige.
        if (!streaming) expect(m.tekst).toContain('Efter fladen.')
      })
    }
  }
})

describe('delta-stykker giver samme DOM som ét samlet render (19)', () => {
  const SPEC = '{"type":"table","title":"æøå 🙂 日本","columns":["a","b"],"rows":[["1","2"],["3","4"]]}'
  const TEKST = omgiv(SPEC)

  function mulberry(seed: number) {
    return () => {
      seed |= 0; seed = (seed + 0x6d2b79f5) | 0
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296
    }
  }

  it('reference: en samlet render er en tabel og ingen kode', () => {
    const { container } = render(<MarkdownRenderer text={TEKST} streaming={false} />)
    expect(container.querySelector('table')).not.toBeNull()
    expect(container.querySelector('pre')).toBeNull()
    expect(maaleRaaJson(container).harRaaJson).toBe(false)
  })

  it('100 seedede fragmenteringer (inkl. midt i markøren) ender i identisk DOM', () => {
    const samlet = render(<MarkdownRenderer text={TEKST} streaming={false} />)
    const reference = normaliser(samlet.container.innerHTML)
    samlet.unmount()
    for (let seed = 1; seed <= 100; seed++) {
      const rnd = mulberry(seed)
      const snit = [...new Set(Array.from({ length: 1 + Math.floor(rnd() * 12) },
        () => Math.floor(rnd() * TEKST.length)))].sort((a, b) => a - b)
      const v = render(<MarkdownRenderer text="" streaming />)
      let ophobet = ''
      let fra = 0
      for (const s of [...snit, TEKST.length]) {
        ophobet += TEKST.slice(fra, s); fra = s
        v.rerender(<MarkdownRenderer text={ophobet} streaming />)
      }
      v.rerender(<MarkdownRenderer text={TEKST} streaming={false} />)
      expect(normaliser(v.container.innerHTML), `seed ${seed}`).toBe(reference)
      v.unmount()
    }
  })

  it('hver eneste to-delt split ender i identisk DOM', () => {
    const samlet = render(<MarkdownRenderer text={TEKST} streaming={false} />)
    const reference = normaliser(samlet.container.innerHTML)
    samlet.unmount()
    for (let i = 1; i < TEKST.length; i++) {
      const v = render(<MarkdownRenderer text={TEKST.slice(0, i)} streaming />)
      v.rerender(<MarkdownRenderer text={TEKST} streaming={false} />)
      expect(normaliser(v.container.innerHTML), `split ${i}`).toBe(reference)
      v.unmount()
    }
  })
})
