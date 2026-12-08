import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { EKSPORT_CSP, eksportérSomHtml, eksportérSomJson, eksportérSomMarkdown } from './fladeEksport'
import type { FladeSpec } from './fladeRevisioner'

const ond = '</script><script>window.pwned=1</script><!-- <img src=x onerror=alert(1)> \u2028'
const spec: FladeSpec = { type: 'table', title: ond, columns: ['a<b'], rows: [[ond]] }

const parse = (html: string) => new DOMParser().parseFromString(html, 'text/html')

/** Kør eksportens eget script mod det parsede dokument (kun i test). */
function tegn(s: FladeSpec): Document {
  const doc = parse(eksportérSomHtml(s))
  new Function('document', doc.querySelectorAll('script')[1]!.textContent!)(doc)
  return doc
}

describe('eksportérSomHtml', () => {
  it('</script> i data bryder ikke dokumentet', () => {
    const doc = parse(eksportérSomHtml(spec))
    expect(doc.querySelectorAll('script')).toHaveLength(2)
    expect(doc.querySelector('img')).toBeNull()
    expect(JSON.parse(doc.getElementById('jarvis-data')!.textContent!)).toEqual(spec)
  })

  it('data tegnes som tekst, aldrig som markup', () => {
    const doc = tegn(spec)
    expect(doc.querySelector('td')!.textContent).toBe(ond)
    expect(doc.querySelector('th')!.textContent).toBe('a<b')
    expect(doc.querySelector('h1')!.textContent).toBe(ond)
    expect(doc.querySelectorAll('script')).toHaveLength(2)
    expect(doc.querySelector('img')).toBeNull()
  })

  it('tegner sammenligning som tabel og andre typer som felter', () => {
    const s = tegn({ type: 'comparison', columns: ['A'], rows: [{ label: 'pris', values: ['1'] }] })
    expect([...s.querySelectorAll('td')].map((x) => x.textContent)).toEqual(['pris', '1'])
    expect(tegn({ type: 'html', html: '<b>x</b>' }).querySelector('b')).toBeNull()
  })

  it('har præcis sandkassens CSP og ingen eval eller netværk', () => {
    const python = readFileSync(resolve(process.cwd(), '../../core/services/widget_dokument.py'), 'utf8')
    const blok = /^CSP = \(\n([\s\S]*?)^\)/m.exec(python)![1]!
    const server = blok.split('\n').map((l) => /^\s*"(.*)"\s*$/.exec(l)?.[1] ?? '').join('')
    expect(EKSPORT_CSP).toBe(server)
    const html = eksportérSomHtml(spec)
    expect(parse(html).querySelector('meta[http-equiv]')!.getAttribute('content')).toBe(server)
    expect(server).not.toContain('unsafe-eval')
    expect(parse(html).querySelectorAll('script')[1]!.textContent).not.toMatch(/eval\(|Function\(|innerHTML|fetch\(/)
  })
})

describe('eksportérSomJson', () => {
  it('bærer skemaversion, taber intet og indeholder intet rå <', () => {
    const ud = eksportérSomJson(spec)
    expect(ud).not.toContain('<')
    expect(JSON.parse(ud)).toEqual({ skema: 'jarvis-flade', skemaversion: 1, spec })
  })

  it('er stabil uanset nøglerækkefølge', () => {
    expect(eksportérSomJson({ type: 't', b: 1, a: { d: 2, c: 3 } }))
      .toBe(eksportérSomJson({ a: { c: 3, d: 2 }, b: 1, type: 't' }))
  })
})

describe('eksportérSomMarkdown', () => {
  it('skriver en tabel og escaper celler', () => {
    expect(eksportérSomMarkdown({ type: 'table', title: 'T', columns: ['a', 'b'], rows: [['x|y', '<s>\nz']] }))
      .toBe('## T\n\n| a | b |\n| --- | --- |\n| x\\|y | &lt;s&gt; z |\n')
  })

  it('</script> overlever ikke som rå markup', () => {
    expect(eksportérSomMarkdown(spec)).not.toContain('<')
  })

  it('skriver lister og nævner udeladte felter', () => {
    const ud = eksportérSomMarkdown({ type: 'keyvalue', items: [{ key: 'PID', value: 7, farve: 'rød' }] })
    expect(ud).toBe('- key: PID · value: 7\n\n<!-- Felter udeladt i Markdown: farve -->\n')
  })

  it('siger ærligt når fladen ikke kan repræsenteres', () => {
    expect(eksportérSomMarkdown({ type: 'scene', title: 'S' })).toContain('"scene" kan ikke repræsenteres')
    const skaev = eksportérSomMarkdown({ type: 'table', columns: ['a'], rows: [['1', '2']] })
    expect(skaev).toContain('kan ikke repræsenteres')
  })

  it('typenavnet kan ikke lukke kommentaren', () => {
    const ud = eksportérSomMarkdown({ type: 'x --> <script>' })
    expect(ud.match(/-->/g)).toHaveLength(1)
    expect(ud).not.toContain('<script')
  })

  it('en boks beholder de børn der kan skrives', () => {
    const ud = eksportérSomMarkdown({
      type: 'box', children: [{ type: 'stats', items: [{ label: 'n', value: '1' }] }, { type: 'chart' }],
    })
    expect(ud).toContain('- label: n · value: 1')
    expect(ud).toContain('"chart" kan ikke')
  })
})
