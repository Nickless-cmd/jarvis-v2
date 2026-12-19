/**
 * Delt tale-region for flader (acceptrække 71).
 *
 * Målt i Chromium + Orca 19/12-2026:
 *  - `role="status"` / `aria-live` giver `container-live: polite` i AT-SPI-træet,
 *    så Orcas live-region-presenter tager den — markup'en er rigtig.
 *  - Men Orcas event_manager afviser gentagne `object:text-changed:insert` fra
 *    samme app inden for 100 ms («multiple instances in short time»,
 *    event_manager.py:343). Undtagelsen i samme filter kræver `section`-rolle OG
 *    et `live`-attribut (event_manager.py:332) — Chrome sætter `container-live`,
 *    ikke `live`, så undtagelsen kan ikke rammes med markup.
 *  - 22 flader der skifter status samtidig gav derfor 22 hændelser hvoraf 21 blev
 *    kastet, og ingen blev talt.
 *
 * Løsningen er derfor ikke mere ARIA men færre hændelser: én region pr. dokument,
 * monteret TOM fra første render, og én samlet besked pr. række af opdateringer.
 */
import { useEffect, useRef, useState } from 'react'

export type TaleHøflighed = 'polite' | 'assertive'

type Tale = { tekst: string; høflighed: TaleHøflighed }

let tale: Tale = { tekst: '', høflighed: 'polite' }
let ventende = new Map<string, TaleHøflighed>()
let timer: ReturnType<typeof setTimeout> | null = null
const lyttere = new Set<(t: Tale) => void>()

/** Melder en status-/fejltekst til den delte region. Identiske tekster i samme
 *  række smelter sammen til én, så en batch af ens statusser bliver én sætning. */
export function sigFlade(tekst: string, høflighed: TaleHøflighed = 'polite') {
  if (!tekst) return
  ventende.set(tekst, høflighed)
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => {
    const tekster = [...ventende.keys()]
    const nogen = [...ventende.values()].includes('assertive')
    tale = {
      tekst: tekster.length === 1 ? (tekster[0] ?? '') : `${tekster.length} flader: ${tekster[0] ?? ''}`,
      høflighed: nogen ? 'assertive' : 'polite',
    }
    ventende = new Map()
    timer = null
    lyttere.forEach((l) => l(tale))
  }, 150)
}

/** Regionen. Begge spor står tomme fra første render: en node der opstår med
 *  teksten på én gang fyrer insert-hændelsen på et element skærmlæseren endnu
 *  ikke har set som live-region. */
export function FladeTale() {
  const [t, sæt] = useState<Tale>(tale)
  useEffect(() => {
    lyttere.add(sæt)
    return () => { lyttere.delete(sæt) }
  }, [])
  return (
    <>
      <section className="kun-skaermlaeser flade-tale" aria-live="polite" aria-atomic="true">
        {t.høflighed === 'polite' ? t.tekst : ''}
      </section>
      <section className="kun-skaermlaeser flade-tale" aria-live="assertive" aria-atomic="true">
        {t.høflighed === 'assertive' ? t.tekst : ''}
      </section>
    </>
  )
}

/** Kandidater til værtsrollen: én region pr. dokument, ellers annoncerer to
 *  flader hver sin kopi af samme besked. */
const kandidater: symbol[] = []
let aktiv: symbol | null = null
const skiftLyttere = new Set<() => void>()

export function useErTaleVaert(): boolean {
  const mig = useRef<symbol>(Symbol('flade-tale'))
  const [, sæt] = useState(0)
  useEffect(() => {
    const id = mig.current
    const l = () => sæt((n) => n + 1)
    kandidater.push(id)
    if (aktiv === null) aktiv = id
    skiftLyttere.add(l)
    skiftLyttere.forEach((x) => x())
    return () => {
      skiftLyttere.delete(l)
      const i = kandidater.indexOf(id)
      if (i >= 0) kandidater.splice(i, 1)
      if (aktiv === id) aktiv = kandidater[0] ?? null
      skiftLyttere.forEach((x) => x())
    }
  }, [])
  return aktiv === mig.current
}

/** Bærer én tekst til den delte region uden selv at være en region — så en
 *  betinget gren (valgkort, værktøj) kan melde fejl uden at kalde hooks. */
export function FladeTaleTekst({ tekst, høflighed = 'polite' }: { tekst: string; høflighed?: TaleHøflighed }) {
  useEffect(() => { if (tekst) sigFlade(tekst, høflighed) }, [tekst, høflighed])
  return null
}
