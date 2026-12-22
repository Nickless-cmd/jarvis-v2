import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { STANDARD_VARIANT, STREAMING_TEXT_VARIANTS } from '../lib/streamingTextTail'

/**
 * FOLDENS TAL SKAL VÆRE ORD-ANIMATIONENS — ikke et tal der LIGNER det.
 *
 * Bjørn 21/11-2026: «så skal foldet bar matche ord animationen.. lige nu sker
 * foldet i et blink». `--dur-fold` er derfor sat til det tidspunkt det sidste
 * ord lander på:
 *
 *     duration + colorDelay + 2 × timeOffsetBetweenParts
 *
 * (tredje ord har `order: 2`, og farve-animationen starter efter `colorDelay`).
 *
 * ## Hvorfor denne vagt findes
 *
 * Tallet blev skrevet 21/11-2026 som 379 ms ud fra `colorDelay: 99`. To dage
 * senere blev `colorDelay` ændret til 40 ms i `lib/streamingTextTail.ts`
 * (23/11: «ikke 5 ord, 2 max 3»), og landing blev dermed 320 ms. `--dur-fold`
 * blev IKKE ændret. Den kørte derfor 59 ms for længe — folden landede EFTER
 * teksten, mens hele pointen var at de skulle lande samtidig.
 *
 * Fejlen kunne ikke fanges af nogen test der kører som standard:
 * `RaekkeTranskript.fold.maaling.test.ts` måler foldens kurve i Chromium, men
 * den er gatet bag `RUN_BROWSER_LAYOUT_MEASUREMENT=1`, og `fadeArverFold.test.ts`
 * kontrollerer kun at CSS'en LÆSER variablen — ikke hvad den står til. Et tal
 * der kan udledes af kilden skal udledes af kilden, ellers er vagten dekoration.
 *
 * MÅLT 23/12-2026: `--dur-fold` stod til 379 ms mens `STANDARD_VARIANT`s
 * landing var 320 ms — 18 % for lang fold, uden en eneste rød test.
 */
describe('--dur-fold matcher ord-animationens landing', () => {
  const tokens = readFileSync(join(__dirname, 'tokens.css'), 'utf8')

  /** Varigheden læses fra CSS'en som den står — ikke fra en kopi i testen. */
  function durFold(): number {
    const m = tokens.match(/--dur-fold:\s*(\d+)ms/)
    if (!m) throw new Error('--dur-fold findes ikke i tokens.css')
    return Number(m[1])
  }

  /** Det tidspunkt det sidste ord (order 2) lander på. */
  function landingFor(variant: keyof typeof STREAMING_TEXT_VARIANTS): number {
    const p = STREAMING_TEXT_VARIANTS[variant]
    return p.duration + p.colorDelay + 2 * p.timeOffsetBetweenParts
  }

  it('den faktiske værdi i tokens.css er udledt af STANDARD_VARIANT', () => {
    expect(durFold()).toBe(landingFor(STANDARD_VARIANT))
  })

  it('den afledte landing for Snappy er 320 ms — den samme som browser-målingen', () => {
    // `streamingTextTail.rytme.maaling.test.ts` måler `order2.landingMs` i
    // Chromium og forventer præcis dette tal. Står de to ikke sammen, er den
    // ene af dem forældet.
    expect(landingFor('Snappy')).toBe(320)
    expect(landingFor(STANDARD_VARIANT)).toBe(durFold())
  })

  it('reduced motion slår folden fra — den må ikke arve ord-animationens tal', () => {
    expect(tokens).toMatch(/--dur-fold:\s*0ms/)
  })
})
