import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * Kaldesteds-vagt (5/12-2026).
 *
 * Fejlen den værner mod blev målt i drift: miljø-panelets subagent-række var
 * synlig, men kunne ikke klikkes — fordi `onOpenAgent` aldrig blev sendt ind
 * fra viewet. Rækken faldt tilbage til en `<span>`.
 *
 * Panelets EGEN test kunne ikke se det: den gav selv proppen og beviste
 * dermed kun at rækken kan klikke NÅR nogen sender handleren. Det er
 * kaldestedet der svigter, så det er kaldestedet der skal måles.
 *
 * Vagten er syntaktisk, ikke semantisk: den ser at proppen er nævnt i
 * elementet, ikke at den gør det rigtige. Det er nok her, fordi den ene
 * fejlform er «proppen mangler helt».
 */
const VIEWS = ['CodeView.tsx', 'ChatView.tsx']

describe('EnvironmentPanel-kaldesteder', () => {
  for (const fil of VIEWS) {
    it(`${fil} sender onOpenAgent ind`, () => {
      const kilde = readFileSync(resolve(process.cwd(), 'src/views', fil), 'utf8')
      const start = kilde.indexOf('<EnvironmentPanel')
      expect(start, `${fil} bruger slet ikke EnvironmentPanel`).toBeGreaterThan(-1)

      const slut = kilde.indexOf('/>', start)
      const props = kilde.slice(start, slut)
      expect(props).toContain('onOpenAgent')
    })
  }
})
