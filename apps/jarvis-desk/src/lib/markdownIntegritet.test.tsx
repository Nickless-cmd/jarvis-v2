import { describe, test, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { delIBlokke } from './markdownBlokke'

/** Semantisk sammenligning: parse HTML til rigtig DOM og fjern tekstnoder der
 *  kun er whitespace. Hel-parse indsætter '\n' mellem blokke, blok-opdelt
 *  limer dem sammen — det er formatering, ikke semantik. */
const NORM = (h: string) => {
  const d = document.createElement('div')
  d.innerHTML = h
  const rens = (n: Node) => {
    for (const c of [...n.childNodes]) {
      // Ren whitespace-node ELLER en tekstnode hvis eneste forskel er
      // trailing/leading whitespace er formatering, ikke semantik.
      if (c.nodeType === Node.TEXT_NODE) {
        const t = c.textContent!.trim()
        if (!t) { c.remove() } else if (t !== c.textContent) { c.textContent = t }
      }
      else rens(c)
    }
  }
  rens(d)
  return d.innerHTML
}
const HEL = (md: string) => NORM(renderToStaticMarkup(<ReactMarkdown remarkPlugins={[remarkGfm]}>{md}</ReactMarkdown>))
const BLOK = (md: string) => NORM(delIBlokke(md).map((b) => renderToStaticMarkup(<ReactMarkdown remarkPlugins={[remarkGfm]}>{b}</ReactMarkdown>)).join(''))

const TILFELDE: Record<string, string> = {
  'loes liste': '- et\n\n- to\n\n- tre\n',
  'taet liste': '- et\n- to\n- tre\n',
  'tabel': '| a | b |\n| --- | --- |\n| 1 | 2 |\n',
  'kodeblok med tom linje': '```ts\nconst a = 1\n\nconst b = 2\n```\n',
  'blokcitat to afsnit': '> citat en\n>\n> citat to\n',
  'blokcitat to afsnit tom linje': '> citat en\n\n> citat to\n',
  'fed over tom linje': 'en **fed\n\n tekst** her\n',
  'reference-definition': 'Se [link][a].\n\n[a]: https://example.com\n',
  'reference-definition foer brug': '[a]: https://example.com\n\nSe [link][a].\n',
  'fodnote': 'Tekst[^1].\n\n[^1]: note her\n',
  'setext-overskrift': 'Overskrift\n==========\n\ntekst\n',
  'nummereret liste 1-start': '3. tre\n4. fire\n',
  'html-blok': '<div>\nlinje\n</div>\n\ntekst\n',
  'indrykket kode': 'tekst\n\n    indrykket kode\n\ntekst\n',
  'thematisk brud': 'en\n\n---\n\nto\n',
  'to kodeblokke': '```\na\n```\n\n```\nb\n```\n',
  'fed tekst i liste': '- **et**\n\n- **to**\n',
  'definition i midten': 'Foerste [a].\n\n[a]: https://example.com\n\nAnden [a].\n',
}

describe('markdownBlokke: blokopdelt parsing er semantisk identisk med hel parsing', () => {
  for (const [navn, md] of Object.entries(TILFELDE)) {
    test(navn, () => {
      const hel = HEL(md); const blok = BLOK(md)
      if (hel !== blok) console.log(`AFVIGER [${navn}]\n  HEL : ${hel}\n  BLOK: ${blok}`)
      expect(blok).toBe(hel)
    })
  }
})

/** Målt 2/12-2026: af 15.524 assistentsvar i `chat_messages` har PRÆCIS ÉT en
 *  fodnote-definition (id=219772) — det er den eneste kørsel hvor filteret kan
 *  gøre noget overhovedet. Derfor måles her på RENDER, ikke på proxyen
 *  `blokEjerNoter`, som tæller 2 «ejere» fordi den også matcher `[^1]:` inde i
 *  inline-kode. Sektionen findes ÉN gang begge veje. Placeringen afviger
 *  bevidst uafprøvet: hel-render lægger den til sidst, blok-render lige efter
 *  den citerende blok. */
test('virkelig kørsel: fodnote-sektionen findes præcis én gang, også blok-opdelt', () => {
  const md = 'Tekst[^1].\n\n---\n\n`[^1]:` er definitionen.\n\n[^1]: note her\n'
  const antal = (h: string) => (h.match(/data-footnotes/g) ?? []).length
  expect(antal(HEL(md))).toBe(1)
  expect(antal(BLOK(md))).toBe(1)
})
