/** Den levende ressource-bro for flader (8/12-2026, Bjoern).
 *
 *  Klienten ejer forbindelsen. Fladen har ingen netvaerksadgang — CSP'en i
 *  `widget_dokument.pak` naegter alt — saa det er HER forbindelsen aabnes og
 *  data postes ind i sandkassen som STRUKTUREREDE rammer. Aldrig kode.
 *
 *  Samme semantik som mobilen: én deskriptor-form, én ramme-form, én
 *  stale-regel. Serveren ejer baade deskriptoren og revisionen.
 */

import { registerLiveSubscription } from './liveSubscriptions'

export interface WidgetLiveDeskriptor {
  kilde: string
  /** Server-generated document identity for frame correlation, not an
   *  authorization credential. */
  instans: string
  stale_efter_s: number
}

export interface WidgetLiveRamme {
  kilde: string
  instans?: string
  revision: number
  data?: unknown
  /** Servergenerationen. Skifter ved genstart, saa revisionen kan starte forfra. */
  epoch?: string
  /** 'data' = ny revision. 'heartbeat' = forbindelsen lever, data uændrede. */
  type?: 'data' | 'heartbeat' | 'revoked'
}

/** Kuverten der sendes IND i sandkassen (9/12-2026, GPT-review).
 *
 *  To typer, ikke én: `type: 'jarvis-live'` er TRANSPORTEN — hvorfor beskeden
 *  kom ind i iframen — og rammens egen art ligger i `ramme`. Da begge laa i
 *  `type`, kraevede sandkassen at typen var baade 'jarvis-live' og 'heartbeat',
 *  saa heartbeat-grenen var utilgaengelig og hver ramme blev afvist.
 *
 *  `epoch` skal MED. Uden den kan sandkassen ikke se en ny servergeneration, og
 *  efter en genstart ville en frisk revision 1 blive afvist som foraeldet. */
export function tilSandkasseRamme(r: WidgetLiveRamme): {
  type: 'jarvis-live'
  ramme: 'data' | 'heartbeat'
  kilde: string
  instans?: string
  epoch?: string
  revision: number
  data?: unknown
} {
  return {
    type: 'jarvis-live',
    ramme: r.type === 'heartbeat' ? 'heartbeat' : 'data',
    kilde: r.kilde,
    instans: r.instans,
    epoch: r.epoch,
    revision: r.revision,
    data: r.data,
  }
}

/** Læs deskriptoren serveren lagde i dokumentet.
 *
 *  Dokumentet ligger i `srcdoc` og kan ikke læses fra klienten — sandkassen har
 *  en uigennemsigtig origin — saa vi læser den ud af den HTML vi allerede har
 *  hentet. Indholdet er server-genereret JSON med `<` escapet til `\u003c`, saa
 *  `[^<]*` er sikkert. Uden en deskriptor er fladen ikke levende, og det er en
 *  gyldig tilstand — ikke en fejl. */
export function laesLiveDeskriptor(html: string): WidgetLiveDeskriptor | null {
  const m = /<script type="application\/json" id="jarvis-live">([^<]*)<\/script>/.exec(html)
  if (!m) return null
  try {
    const d = JSON.parse(m[1]!) as Partial<WidgetLiveDeskriptor>
    const kilde = typeof d.kilde === 'string' ? d.kilde.trim() : ''
    if (!kilde) return null
    const instans = typeof d.instans === 'string' ? d.instans.trim() : ''
    // Uden en server-afledt instans kan stroemmen ikke bindes til DENNE
    // flade. Vi aabner ikke en forbindelse vi ikke kan holde adskilt.
    if (!instans) return null
    const stale = Number(d.stale_efter_s)
    return {
      kilde,
      instans,
      stale_efter_s: Number.isFinite(stale) && stale > 0 ? stale : 20,
    }
  } catch {
    return null
  }
}

/** Aabn den autoriserede forbindelse og kald `onRamme` for hver NY revision.
 *
 *  Genopretter sig selv med backoff: en flade der holder op med at opdatere
 *  fordi netvaerket blinkede, ser doed ud uden at vaere det. `abort` lukker
 *  baade forbindelsen og eventuelle ventende genforsoeg.
 *
 *  Revisionen skal STIGE — samme regel som sandkassen haandhaever. En forsinket
 *  eller genafspillet ramme maa ikke overskrive en nyere. */
export function streamWidgetLive(
  config: { apiBaseUrl: string; authToken?: string | null },
  kilde: string,
  instans: string,
  onRamme: (r: WidgetLiveRamme) => void,
  onStatus?: (s: 'forbundet' | 'afbrudt' | 'revoked') => void,
  attachmentId?: string,
): { abort: () => void } {
  const ctrl = new AbortController()
  let stoppet = false
  let backoff = 1000
  // Cursor belongs to the subscription, including all reconnects.
  let sidsteRev = -1
  let sidsteEpoch: string | undefined
  let retryTimer: ReturnType<typeof setTimeout> | undefined
  let wakeRetry: (() => void) | undefined

  const soeg = async (): Promise<void> => {
    const url = new URL(`/widgets/live/${encodeURIComponent(kilde)}`, config.apiBaseUrl)
    url.searchParams.set('interval_s', '5')
    url.searchParams.set('instans', instans)
    if (attachmentId) url.searchParams.set('attachment', attachmentId)
    if (sidsteEpoch) {
      url.searchParams.set('epoch', sidsteEpoch)
      url.searchParams.set('siden_revision', String(sidsteRev))
    }
    const headers: Record<string, string> = { Accept: 'text/event-stream' }
    if (config.authToken) headers.Authorization = `Bearer ${config.authToken}`
    let resp: Response
    try {
      resp = await fetch(url.toString(), { headers, signal: ctrl.signal })
    } catch {
      return
    }
    if (stoppet) { void resp.body?.cancel().catch(() => {}); return }
    if (resp.status === 401 || resp.status === 403) { stoppet = true; onStatus?.('revoked'); return }
    if (resp.status === 429) {
      const retry = Number(resp.headers.get('Retry-After'))
      backoff = Math.max(backoff, Number.isFinite(retry) && retry > 0 ? Math.min(retry * 1000, 30_000) : 5000)
      return
    }
    if (!resp.ok || !resp.body) return
    onStatus?.('forbundet')
    backoff = 1000
    const reader = resp.body.getReader()
    const dec = new TextDecoder()
    let buf = ''
    try {
      for (;;) {
        const { value, done } = await reader.read()
        if (done || stoppet) break
        buf += dec.decode(value, { stream: true })
        let i: number
        while ((i = buf.indexOf('\n\n')) !== -1) {
          const blok = buf.slice(0, i)
          buf = buf.slice(i + 2)
          for (const linje of blok.split('\n')) {
            if (stoppet) return
            if (!linje.startsWith('data:')) continue
            try {
              const r = JSON.parse(linje.slice(5).trim()) as WidgetLiveRamme
              if (!r || typeof r !== 'object') continue
              // Reject foreign frames before they can reset epoch/revision or freshness.
              if (r.kilde !== kilde || r.instans !== instans) continue
              if (r.type === 'revoked') { stoppet = true; onStatus?.('revoked'); ctrl.abort(); return }
              if (!Number.isSafeInteger(r.revision) || r.revision < 0) continue
              // Only a heartbeat for the current snapshot can prove freshness.
              if (r.type === 'heartbeat') {
                if (r.epoch === sidsteEpoch && r.revision === sidsteRev) onRamme(r)
                continue
              }
              if (r.type !== undefined && r.type !== 'data') continue
              // A new server generation must begin with a complete data frame.
              if (r.epoch && r.epoch !== sidsteEpoch) {
                sidsteEpoch = r.epoch
                sidsteRev = -1
              }
              if (r.epoch !== sidsteEpoch || r.revision <= sidsteRev) continue
              sidsteRev = r.revision
              onRamme(r)
            } catch {
              /* en uparsebar ramme er ikke en grund til at lukke broen */
            }
          }
        }
      }
    } catch {
      /* aborted eller netvaerksfejl — genforsoeg nedenfor */
    } finally {
      try { reader.releaseLock() } catch { /* noop */ }
    }
  }

  const loekke = async () => {
    while (!stoppet) {
      await soeg()
      if (stoppet) break
      onStatus?.('afbrudt')
      if (stoppet) break
      await new Promise<void>((resolve) => {
        wakeRetry = resolve
        retryTimer = setTimeout(resolve, backoff)
      })
      retryTimer = undefined
      wakeRetry = undefined
      backoff = Math.min(backoff * 2, 30_000)
    }
  }
  void loekke()
  let afmeld = () => {}
  const abort = () => {
    stoppet = true
    ctrl.abort()
    clearTimeout(retryTimer)
    wakeRetry?.()
    afmeld()
  }
  afmeld = registerLiveSubscription(abort)
  return { abort }
}
