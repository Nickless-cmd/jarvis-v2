/** Den levende ressource-bro for flader — MOBILEN (8/12-2026, Bjoern).
 *
 *  Samme kontrakt som `apps/jarvis-desk/src/lib/widgetLive.ts`: én
 *  deskriptor-form, én ramme-form, én revisions-regel. To filer fordi det er to
 *  apps, men de maa ikke drive fra hinanden — en flade der virker i desk skal
 *  ogsaa vaere levende paa telefonen.
 *
 *  Klienten ejer forbindelsen. Fladen har ingen netvaerksadgang; data kommer
 *  ind som STRUKTUREREDE rammer gennem WebView'ens postMessage.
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
 *  Samme kontrakt som desk: `type: 'jarvis-live'` er transporten, rammens art
 *  ligger i `ramme`, og `epoch` følger med. Mobilen sender kuverten som en
 *  JSON-STRENG gennem WebView.postMessage; desk sender et objekt. Derfor
 *  serialiseres den i komponenten, ikke her. */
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

/** Læs deskriptoren serveren lagde i dokumentet. Uden den er fladen ikke
 *  levende, og det er en gyldig tilstand — ikke en fejl. */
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
 *  Genopretter sig selv med backoff, og `abort` lukker baade forbindelsen og
 *  ventende genforsoeg. Revisionen skal STIGE — en foraeldet ramme maa ikke
 *  overskrive en nyere. */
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
              /* en uparsebar ramme lukker ikke broen */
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
