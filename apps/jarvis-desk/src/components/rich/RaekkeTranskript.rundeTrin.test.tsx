import { describe, expect, it } from 'vitest'
import { fireEvent, render, waitFor } from '@testing-library/react'
import { FoldScenarie } from '../../test-support/FoldScenarie'
import type { ContentBlock } from '../../lib/sseProtocol'

/**
 * Rundelinjen i code mode — beskrivelsen, ikke listen.
 *
 * Kontrakten er ændret 1/12-2026 (Bjørn): «Den voksende liste af aktiveTrin
 * fjernes fra den automatiske aktive præsentation. Alle arbejdstrin bevares og
 * er fortsat tilgængelige ved udfoldning.» Linjen bærer selv den levende
 * arbejdsbeskrivelse gennem `TitelCrossfade`; trinnene ligger i folden.
 *
 * Den anden halvdel af kontrakten: beskrivelsen må ikke falde tilbage til
 * datid mens runden afventer sin syntese — den skifter først ved den visuelle
 * overdragelse.
 */

const kald = (
  id: string,
  input: Record<string, unknown>,
  status?: 'running' | 'done' | 'error',
  navn = 'bash',
): ContentBlock => ({
  type: 'tool_use', id, name: navn, input, ...(status ? { status } : {}),
})
const tekst = (t: string): ContentBlock => ({ type: 'text', text: t })

const overskrift = (c: HTMLElement) =>
  c.querySelector('.rv-arbejdsfortaelling')?.textContent ?? null
const trin = (c: HTMLElement) => Array.from(c.querySelectorAll('.rv-trinRaekke'))
function meta(c: HTMLElement) {
  const button = c.querySelector('.rv-arbejdsknap')
  expect(button?.querySelector('.rv-arbejdsmeta')).toBeNull()
  return c.querySelector('.rv-arbejdsdetaljer .rv-arbejdsmeta')?.textContent ?? null
}
const detaljer = (c: HTMLElement) => c.querySelector('.rv-arbejdsdetaljer')

/** Uden streaming er TURENS fold lukket, og så rendres runderne slet ikke.
 *  Det er den eksisterende adfærd (hovedet er turens resultat) — ikke noget
 *  denne ændring indfører. Åbn den, så runderne kan måles. */
function aabnTur(c: HTMLElement) {
  const hoved = c.querySelector('.rv-tur')
  if (hoved?.getAttribute('aria-expanded') === 'false') fireEvent.click(hoved)
}

describe('Rundelinjen — linjen bærer beskrivelsen, ikke en liste', () => {
  it('1. den aktive linje viser serverens working_step — uden en voksende trin-liste', async () => {
    const { container } = render(
      <FoldScenarie
        blocks={[
          kald('t1', { command: 'git status' }, 'done'),
          kald('t2', { command: 'npx vitest run' }, 'running'),
        ]}
        streaming workingStep="Tester rendering i Chromium…" />)

    // Linjen ER beskrivelsen — serverens egen formulering.
    await waitFor(() => expect(overskrift(container)).toBe('Tester rendering i Chromium…'))
    // Bjørn 1/12-2026: listen under linjen er fjernet fra den automatiske
    // aktive præsentation. Ingen trin-rækker, ingen trin-container.
    expect(trin(container)).toHaveLength(0)
    expect(container.querySelector('.rv-trin')).toBeNull()
    expect(meta(container)).toBeNull()
  })

  it('1b. trinnene bevares og er tilgængelige ved udfoldning', () => {
    const { container } = render(
      <FoldScenarie
        blocks={[
          kald('t1', { command: 'git status' }, 'done'),
          kald('t2', { command: 'npx vitest run' }, 'running'),
        ]}
        streaming workingStep="Tester rendering i Chromium…" />)

    aabnTur(container)
    fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
    // Historikken (niveau 3) er stadig hele sandheden om hvad der blev kaldt.
    expect(detaljer(container)!.hasAttribute('hidden')).toBe(false)
    expect(container.textContent).toContain('git status')
    expect(container.textContent).toContain('npx vitest')
  })

  it('2. beskrivelsen falder IKKE til datid mens runden afventer sin syntese', async () => {
    // Kaldet er mekanisk færdigt (`koerer` er falsk), men runden er endnu ikke
    // visuelt overdraget. Bjørn: «Når runden afventer sin syntese, må
    // beskrivelsen ikke falde tilbage til datid før den visuelle overdragelse.»
    const { container } = render(
      <FoldScenarie
        blocks={[kald('t1', { command: 'git status' }, 'done')]}
        streaming workingStep="Læser resultatet…" />)
    await waitFor(() => expect(overskrift(container)).toBe('Læser resultatet…'))
  })

  it('3. kun den sidste runde er aktiv — de afsluttede bærer ingen staffage', () => {
    const { container } = render(
      <FoldScenarie
        blocks={[
          kald('t1', { command: 'git status' }, 'done'),
          tekst('Første del er på plads.'),
          kald('t2', { command: 'ls src' }, 'done'),
          tekst('Nu ser jeg på komponenterne.'),
          kald('t3', { command: 'rg CSS' }, 'done'),
          kald('t4', { command: 'npx vitest run' }, 'running'),
        ]}
        streaming workingStep="Tester rendering i Chromium…" />)

    // Ingen trin-lister overhovedet — hverken på den aktive eller de afsluttede.
    expect(container.querySelectorAll('.rv-trin')).toHaveLength(0)
    // De to afsluttede runder bærer hverken trin-liste eller meta: de gik
    // som de skulle, og så er der intet at advare om (Bjørn 15/11-2026).
    expect(container.querySelectorAll('.rv-arbejdsmeta')).toHaveLength(0)
  })
})

describe('Rundelinjen — ærlighed når noget ikke gik som det skulle', () => {
  it('4. en fejlet runde fremstår ikke som en succes', () => {
    const { container } = render(
      <FoldScenarie
        blocks={[kald('t1', { command: 'curl /health' }, 'error')]}
        streaming={false} />)
    aabnTur(container)
    expect(trin(container)).toHaveLength(0)
    expect(meta(container)).toContain('1 fejlede')
  })

  it('4b. et kald der aldrig svarede markeres som afbrudt, ikke som fuldført', () => {
    const { container } = render(
      <FoldScenarie
        blocks={[
          kald('t1', { command: 'git status' }, 'done'),
          kald('t2', { command: 'sleep 900' }, 'running'),
        ]}
        streaming={false} />)
    aabnTur(container)
    const button = container.querySelector('.rv-arbejdsknap')!
    expect(button).not.toHaveTextContent('uden resultat')
    expect(container.querySelector('.rv-arbejdsmeta')).not.toBeVisible()
    fireEvent.click(button)
    expect(button).not.toHaveTextContent('uden resultat')
    expect(meta(container)).toContain('1 uden resultat')
    expect(container.querySelector('.rv-arbejdsmeta')).toBeVisible()
  })
})

describe('Rundelinjen — genindlæsning og historik', () => {
  it('5. en genåbnet session viser resultatet, ikke en proces der ikke kører', () => {
    const { container } = render(
      <FoldScenarie
        blocks={[
          kald('t1', { command: 'git status' }, 'done'),
          kald('t2', { command: 'npx vitest run' }, 'done'),
        ]}
        streaming={false} />)
    aabnTur(container)
    // Ingen markering af aktivitet: der ER ingen aktivitet.
    expect(container.querySelector('[data-aktiv-runde]')).toBeNull()
    expect(trin(container)).toHaveLength(0)
    expect(meta(container)).toBeNull()
  })

  it('6. samme DOM-node og ikon gennem hele runden — identiteten skifter ikke', async () => {
    const { container, rerender } = render(
      <FoldScenarie
        blocks={[kald('t1', { command: 'git status' }, 'running')]}
        streaming workingStep="Læser…" />)
    const knap = container.querySelector('.rv-arbejdsknap')
    const ikon = container.querySelector('.rv-arbejdsikon')
    expect(knap).toBeTruthy()
    expect(ikon).toBeTruthy()

    // Kaldet svarer, og beskrivelsen skifter — men det er SAMME linje.
    rerender(
      <FoldScenarie
        blocks={[kald('t1', { command: 'git status' }, 'done')]}
        streaming workingStep="Skriver…" />)
    expect(container.querySelector('.rv-arbejdsknap')).toBe(knap)
    expect(container.querySelector('.rv-arbejdsikon')).toBe(ikon)
    await waitFor(() => expect(overskrift(container)).toBe('Skriver…'))
  })

  it('7. historikken kan foldes ud efter runden er afsluttet', () => {
    const { container } = render(
      <FoldScenarie
        blocks={[
          kald('t1', { command: 'git status' }, 'done'),
          kald('t2', { command: 'npx vitest run' }, 'done'),
        ]}
        streaming={false} />)
    aabnTur(container)
    expect(detaljer(container)!.hasAttribute('hidden')).toBe(true)
    fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
    // Værktøjskaldene ligger stadig i den udfoldede historik (niveau 3).
    expect(detaljer(container)!.hasAttribute('hidden')).toBe(false)
    // Fold-tilstanden er pilens sag, ikke en tekst på linjen.
    expect(meta(container)).toBeNull()
  })

  it('8. et gemt kald med et resultat siger intet — udfaldet er ikke en påstand', () => {
    // Ved reload folder `foldToolResults` det persisterede `tool_result` ind på
    // sit `tool_use` og sætter `status`. Målt i den levende base: 1.211 kald,
    // 1.211 resultater — alle afsluttede. Der er derfor intet at advare om.
    const { container } = render(
      <FoldScenarie
        blocks={[
          kald('p1', { command: 'git status' }, 'done'),
          kald('p2', { command: 'npx vitest run' }, 'done'),
          tekst('Færdig.'),
        ]}
        streaming={false} />)
    aabnTur(container)
    expect(trin(container)).toHaveLength(0)
    expect(meta(container)).toBeNull()
  })

  it('9. et kald huset har stemplet «uden resultat» meldes stadig ærligt', () => {
    // `afslutForladteKald` sætter `anomali` på et kald der aldrig fik et svar.
    // Stemplet skal kunne læses i foldens detaljer.
    const forladt = {
      ...kald('p3', { command: 'git status' }, 'done'),
      anomali: 'uden-resultat' as const,
    }
    const { container } = render(
      <FoldScenarie blocks={[forladt, tekst('Færdig.')]} streaming={false} />)
    aabnTur(container)
    expect(meta(container)).toContain('uden resultat')
  })
})
