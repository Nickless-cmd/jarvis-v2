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
 * De to spor har hver sin tekst, så en opdatering af det ene ikke tømmer det andet.
 */
import { useEffect, useRef, useState } from 'react'

export type TaleHøflighed = 'polite' | 'assertive'

type Tale = { tekst: string; høflighed: TaleHøflighed }

let senestePolite = ''
let senesteAssertiv = ''
let ventende = new Map<string, TaleHøflighed>()
let timer: ReturnType<typeof setTimeout> | null = null
const lyttere = new Set<(t: Tale) => void>()

/** Melder en status-/fejltekst til den delte region. Identiske tekster i samme
 *  række smelter sammen til én; forskellige tekster bevares alle, så en fejl
 *  ikke kan overskrives af en senere status i samme batch. */
export function sigFlade(tekst: string, høflighed: TaleHøflighed = 'polite') {
  if (!tekst) return
  ventende.set(tekst, høflighed)
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => {
    const poster = [...ventende.entries()]
    ventende = new Map()
    timer = null
    const unikke = [...new Set(poster.map(([t]) => t))]
    const nogen = poster.some(([, h]) => h === 'assertive')
    const samlet = unikke.length === 1 ? (unikke[0] ?? '') : `${unikke.length} flader: ${unikke.join('; ')}`
    const besked: Tale = { tekst: samlet, høflighed: nogen ? 'assertive' : 'polite' }
    if (besked.høflighed === 'assertive') senesteAssertiv = samlet
    else senestePolite = samlet
    lyttere.forEach((l) => l(besked))
  }, 150)
}

/** Regionen. Begge spor står tomme fra første render: en node der opstår med
 *  teksten på én gang fyrer insert-hændelsen på et element skærmlæseren endnu
 *  ikke har set som live-region. */
export function FladeTale() {
  const [polite, sætPolite] = useState(senestePolite)
  const [assertiv, sætAssertiv] = useState(senesteAssertiv)
  useEffect(() => {
    const lytter = (t: Tale) => {
      if (t.høflighed === 'assertive') sætAssertiv(t.tekst)
      else sætPolite(t.tekst)
    }
    lyttere.add(lytter)
    return () => { lyttere.delete(lytter) }
  }, [])
  return (
    <>
      <section className="kun-skaermlaeser flade-tale" aria-live="polite" aria-atomic="true">
        {polite}
      </section>
      <section className="kun-skaermlaeser flade-tale" aria-live="assertive" aria-atomic="true">
        {assertiv}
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
