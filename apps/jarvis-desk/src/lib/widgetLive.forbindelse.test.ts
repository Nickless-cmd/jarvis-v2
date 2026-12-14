// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it, vi } from 'vitest'
import { tilSandkasseRamme, type WidgetLiveRamme } from './widgetLive'

/** HELE FORBINDELSEN, ikke halvdelen (9/12-2026, GPT-review).
 *
 *  De to integrationsfejl GPT fandt, kunne begge overleve enhver test der kun
 *  kiggede paa den ene side af sømmen:
 *
 *   1. komponenterne videresendte hverken `epoch` eller rammens type, og
 *   2. sandkassen kraevede `d.type === 'jarvis-live'` OG bagefter
 *      `d.type === 'heartbeat'` — en gren der aldrig kunne naas.
 *
 *  Derfor koerer testen her SANDKASSENS EGEN JS (laest ud af
 *  `core/services/widget_dokument.py`, saa den ikke kan drive fra serveren) og
 *  fodrer den med kuverter bygget af KLIENTENS EGEN funktion
 *  (`tilSandkasseRamme`). En test der selv skrev kuverten ville gentage
 *  implementeringen og bevise intet.
 */

// `import.meta.url` er en http-URL i vitest's jsdom-enhed, saa stien løses fra
// appens arbejdsmappe i stedet (vitest kører med apps/jarvis-desk som cwd).
const PY = resolve(process.cwd(), '../../core/services/widget_dokument.py')

/** Sandkassens script som browseren ville se det: serverens template med
 *  kildenavnet og stale-graensen sat ind. */
function sandkasseJs(kilde: string, staleMs: number): string {
  const src = readFileSync(PY, 'utf8')
  const m = /_LIVE_JS_TMPL = """([\s\S]*?)"""/.exec(src)
  if (!m) throw new Error('fandt ikke _LIVE_JS_TMPL i widget_dokument.py')
  return m[1]!.replace('%s', JSON.stringify(kilde)).replace('%d', String(staleMs)).replace('%s', JSON.stringify('ours'))
}

/** Start en flade. Unik kilde pr. test, saa lyttere fra en tidligere test ikke
 *  ogsaa besvarer denne tests rammer. */
function startFlade(kilde: string, staleMs = 20_000): void {
  new Function(sandkasseJs(kilde, staleMs))()
}

function sendObjekt(kilde: string, ramme: Omit<WidgetLiveRamme, 'kilde'>): void {
  // Desk sender et OBJEKT gennem iframens postMessage.
  window.dispatchEvent(
    new MessageEvent('message', { data: tilSandkasseRamme({ kilde, instans: 'ours', ...ramme }) }),
  )
}

function sendStreng(kilde: string, ramme: Omit<WidgetLiveRamme, 'kilde'>): void {
  // Mobilens WebView.postMessage leverer en STRENG.
  window.dispatchEvent(
    new MessageEvent('message', {
      data: JSON.stringify(tilSandkasseRamme({ kilde, instans: 'ours', ...ramme })),
    }),
  )
}

interface Flade {
  jarvis: {
    live: {
      erStale: () => boolean
      revision: () => number
      abonner: (cb: (f: { stale: boolean; revision: number; data: unknown }) => void) => () => void
    }
  }
}

const flade = () => (window as unknown as Flade).jarvis

describe('den levende forbindelse ende-til-ende', () => {
  it('fladen modtager data gennem den todelte kuvert', () => {
    startFlade('e2e-data')
    const set: Array<{ stale: boolean; revision: number; data: unknown }> = []
    flade().live.abonner((f) => set.push(f))

    sendObjekt('e2e-data', { revision: 3, epoch: 'gen1', type: 'data', data: { load1: 0.5 } })

    expect(set).toHaveLength(1)
    expect(set[0]!.data).toEqual({ load1: 0.5 })
    expect(set[0]!.stale).toBe(false)
    expect(flade().live.revision()).toBe(3)
  })

  it('heartbeat holder fladen frisk UDEN at kalde abonnenten med data', () => {
    vi.useFakeTimers()
    startFlade('e2e-heartbeat')
    const set: Array<{ stale: boolean; revision: number; data: unknown }> = []
    flade().live.abonner((f) => set.push(f))

    sendObjekt('e2e-heartbeat', { revision: 3, epoch: 'gen1', type: 'data', data: { load1: 0.5 } })
    expect(set).toHaveLength(1)

    vi.advanceTimersByTime(15_000)
    sendObjekt('e2e-heartbeat', { revision: 3, epoch: 'gen1', type: 'heartbeat' })

    // 15 s siden heartbeat, 30 s siden data: stadig frisk, og ingen ny data.
    vi.advanceTimersByTime(15_000)
    expect(flade().live.erStale()).toBe(false)
    expect(set).toHaveLength(1)

    // Uden et nyt heartbeat skal den nu melde sig foraeldet — ellers ville
    // «foraeldet» aldrig kunne indtraede, og statusen ville vaere teater.
    vi.advanceTimersByTime(10_000)
    expect(flade().live.erStale()).toBe(true)
    vi.useRealTimers()
  })

  it('en ny servergeneration accepteres selv om revisionen starter forfra', () => {
    startFlade('e2e-epoch')
    const set: Array<{ stale: boolean; revision: number; data: unknown }> = []
    flade().live.abonner((f) => set.push(f))

    sendObjekt('e2e-epoch', { revision: 7, epoch: 'gen1', type: 'data', data: { a: 1 } })
    // Serveren er genstartet: revisionen er 1 igen. Uden epoch ville 1 <= 7
    // blive afvist som foraeldet, og fladen ville se doed ud.
    sendObjekt('e2e-epoch', { revision: 1, epoch: 'gen2', type: 'data', data: { a: 2 } })

    expect(set.map((f) => f.revision)).toEqual([7, 1])
    expect(set[1]!.data).toEqual({ a: 2 })
  })

  it('mobilens streng-form naar ogsaa frem', () => {
    startFlade('e2e-streng')
    const set: Array<{ stale: boolean; revision: number; data: unknown }> = []
    flade().live.abonner((f) => set.push(f))

    sendStreng('e2e-streng', { revision: 2, epoch: 'gen1', type: 'data', data: { x: 1 } })

    expect(set).toHaveLength(1)
    expect(set[0]!.data).toEqual({ x: 1 })
  })

  it('en foraeldet revision overskriver ikke en nyere', () => {
    startFlade('e2e-foraeldet')
    const set: Array<{ stale: boolean; revision: number; data: unknown }> = []
    flade().live.abonner((f) => set.push(f))

    sendObjekt('e2e-foraeldet', { revision: 4, epoch: 'gen1', type: 'data', data: { n: 4 } })
    sendObjekt('e2e-foraeldet', { revision: 2, epoch: 'gen1', type: 'data', data: { n: 2 } })

    expect(set.map((f) => f.revision)).toEqual([4])
  })

  it('ukendt rammetype afvises frem for at blive laest som data', () => {
    startFlade('e2e-ukendt')
    const set: Array<{ stale: boolean; revision: number; data: unknown }> = []
    flade().live.abonner((f) => set.push(f))

    window.dispatchEvent(
      new MessageEvent('message', {
        data: { type: 'jarvis-live', ramme: 'kode', kilde: 'e2e-ukendt', revision: 1, data: { x: 1 } },
      }),
    )

    expect(set).toHaveLength(0)
  })
})

it.each(['object', 'string'] as const)('rejects foreign instance data and heartbeat in the %s sandbox transport', transport => {
  vi.useFakeTimers()
  try {
    const source = `instance-${transport}`
    startFlade(source)
    const seen: Array<{ revision: number; data: unknown }> = []
    flade().live.abonner(frame => seen.push(frame))
    const send = transport === 'object' ? sendObjekt : sendStreng
    send(source, { instans: 'ours', epoch: 'one', revision: 5, type: 'data', data: { n: 5 } })
    vi.advanceTimersByTime(15_000)
    send(source, { instans: 'other', epoch: 'foreign', revision: 999, type: 'data', data: { bad: true } })
    send(source, { instans: 'other', epoch: 'foreign', revision: 1000, type: 'heartbeat' })
    expect(flade().live.revision()).toBe(5)
    expect(seen).toHaveLength(1)
    vi.advanceTimersByTime(6_000)
    expect(flade().live.erStale()).toBe(true)
    send(source, { instans: 'ours', epoch: 'one', revision: 6, type: 'data', data: { n: 6 } })
    expect(flade().live.erStale()).toBe(false)
    expect(seen.at(-1)?.data).toEqual({ n: 6 })
  } finally {
    vi.useRealTimers()
  }
})


it('keeps an older installed host envelope compatible during rollout', () => {
  startFlade('legacy-host')
  const seen: unknown[] = []
  flade().live.abonner(frame => seen.push(frame.data))
  window.dispatchEvent(new MessageEvent('message', {
    data: { type: 'jarvis-live', ramme: 'data', kilde: 'legacy-host', epoch: 'one', revision: 1, data: { legacy: true } },
  }))
  expect(seen).toEqual([{ legacy: true }])
})
