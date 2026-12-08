/**
 * G5: fladens instans skal stå STILLE gennem streaming.
 *
 * GPT's review 8/12-2026 rejste det præcise spørgsmål: source-line-nøglen
 * (`blokId#L<linje>`) skal være stabil gennem streaming, replay og
 * redigeringer — ellers får fladen en ny identitet midt i turen, og dens
 * gemte historik ser ud til at forsvinde for brugeren.
 *
 * Filen beviser to ting, og observerer dem gennem det FAKTISKE netværkskald
 * frem for gennem en intern variabel: det er den URL serveren ser, og dermed
 * den identitet revisionen lander på.
 *
 *  1. Tekst der vokser EFTER fladen flytter ikke dens instans.
 *  2. To flader i samme besked får hver sin instans — de deler ikke historik.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, waitFor } from '@testing-library/react'
import { MarkdownRenderer } from './MarkdownRenderer'
import { FladeApiContext, FladePraesentationContext } from './NativeRichBlock'

const apiFetch = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', () => ({ apiFetch }))

const config = { apiBaseUrl: 'http://x', authToken: 't' }

const FLADE =
  '```jarvis-ui\n{"type":"control","title":"K","fields":[{"kind":"slider","bind":"antal","label":"Antal","min":0,"max":100,"value":10}]}\n```'

function vis(text: string) {
  return render(
    <FladeApiContext.Provider value={config}>
      <FladePraesentationContext.Provider
        value={{ sessionId: 's1', beskedId: 'm1', instans: '0' }}
      >
        <MarkdownRenderer text={text} streaming={false} blokId="blok-1" />
      </FladePraesentationContext.Provider>
    </FladeApiContext.Provider>,
  )
}

/**
 * Det argument serveren faktisk blev kaldt med — det er identiteten den ser.
 *
 * `apiFetch(config, path)` tager TO argumenter: konfigurationen og stien.
 * Første udgave målte `String(args[0])` → «[object Object]» for alle kald, og
 * anden udgave målte `JSON.stringify(args[0])` → kun konfigurationen, som er
 * identisk for begge flader. Begge gange så testen ud som en ægte
 * isolationsfejl mens den målte intet (målt 8/12-2026). Stien er args[1], og
 * hele kaldet serialiseres derfor.
 */
const sidsteKald = (): string => JSON.stringify(apiFetch.mock.calls.at(-1) ?? null)

afterEach(() => apiFetch.mockReset())

describe('fladens instans gennem streaming', () => {
  it('skifter ikke når teksten EFTER fladen vokser', async () => {
    apiFetch.mockResolvedValue(null)

    // Fladen henter KUN én gang pr. mount, så en rerender giver ikke et nyt
    // kald at sammenligne. Vi måler derfor to friske mounts: samme blok-id,
    // samme besked — men tekst der er vokset efter fladen, præcis som halen
    // ankommer under streaming.
    const kort = vis(`Indledning\n\n${FLADE}\n`)
    await waitFor(() => expect(apiFetch).toHaveBeenCalled())
    const kaldKort = sidsteKald()
    expect(kaldKort).not.toBe('null')
    kort.unmount()

    apiFetch.mockClear()
    vis(`Indledning\n\n${FLADE}\n\nMere tekst der ankom under streaming.\n`)
    await waitFor(() => expect(apiFetch).toHaveBeenCalled())
    expect(sidsteKald()).toBe(kaldKort)
  })

  it('giver to flader i samme besked hver sin instans', async () => {
    apiFetch.mockResolvedValue(null)
    vis(`Første afsnit\n\n${FLADE}\n\nAndet afsnit\n\n${FLADE}\n`)

    await waitFor(() => expect(apiFetch.mock.calls.length).toBeGreaterThanOrEqual(2))
    const kald = apiFetch.mock.calls.map((c) => JSON.stringify(c))
    // Samme blok-id, forskellige flader: kun source-linjen kan skelne dem.
    expect(new Set(kald).size).toBe(2)
  })
})
