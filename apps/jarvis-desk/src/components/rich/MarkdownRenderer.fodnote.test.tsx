import { describe, it, expect } from 'vitest'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MarkdownRenderer } from './MarkdownRenderer'
import { SettingsProvider } from '../../contexts/SettingsContext'

/**
 * Fodnote-definitioner er dokument-globale: referencen `[^1]` bliver først en
 * rigtig `<sup>` når definitionen findes i SAMME parse. `delIBlokke` falder
 * derfor tilbage til hele teksten når den ser en definition.
 *
 * Prisen måles her: falder strukturen fra N blokke til én, remountes alle
 * allerede viste paragraffer. Testen kræver BÅDE at semantikken er rigtig til
 * sidst OG at paragrafferne beholder deres DOM-node gennem forløbet.
 */
const wrap = (ui: ReactElement) => <SettingsProvider>{ui}</SettingsProvider>

describe('fodnote-definition der ankommer sent i streamen', () => {
  it('bevarer paragraffernes DOM-identitet og giver korrekt fodnote-semantik', () => {
    // Tre blokke: den midterste er ALDRIG den levende sidste blok, så testen
    // måler fodnote-ankomsten — ikke den normale overgang fra levende til
    // færdig blok (som med vilje remounter, målt 30/11-2026).
    const foer = 'Første afsnit med en reference[^1].\n\nAndet afsnit uden note.\n\nTredje afsnit.'
    const efter = `${foer}\n\n[^1]: Selve noteteksten.`

    const { container, rerender } = render(
      wrap(<MarkdownRenderer text={foer} streaming hale bevarBlokke />),
    )
    const pFoer = Array.from(container.querySelectorAll('p'))
    expect(pFoer).toHaveLength(3)
    // Før definitionen findes: referencen er rå tekst, ingen sektion.
    expect(container.querySelector('section[data-footnotes]')).toBeNull()

    rerender(wrap(<MarkdownRenderer text={efter} streaming={false} hale={false} bevarBlokke />))

    // Semantik: referencen er nu en rigtig fodnote-reference (i `<sup>`), og
    // noten findes i dokumentets sektion. Selve `<a>`-elementet erstattes af
    // rendererens `a`-komponent med en `<span>` fordi `safeLinkHref` afviser
    // `#`-fragmenter — det er en præeksisterende egenskab, ikke denne ændring.
    expect(container.querySelector('sup')).toBeTruthy()
    expect(container.querySelector('section[data-footnotes]')).toBeTruthy()
    expect(container.textContent).toContain('Selve noteteksten.')
    // Kun ÉN sektion: de øvrige blokke bærer definitionen men dropper noterne.
    expect(container.querySelectorAll('section[data-footnotes]')).toHaveLength(1)

    // Kontinuitet: de paragraffer der IKKE citerer noten er de samme DOM-noder.
    // (Noterne ejes af den citerende blok og står derfor efter den — ikke til
    // dokumentets slutning som ved hel-parse. Afvejningen er bevidst: korrekt
    // indhold og uændret blokantal frem for korrekt placering.)
    const find = (txt: string) =>
      Array.from(container.querySelectorAll('p')).find((x) => x.textContent?.startsWith(txt))
    expect(find('Andet afsnit')).toBe(pFoer[1])
    expect(find('Tredje afsnit')).toBe(pFoer[2])
  })
})
