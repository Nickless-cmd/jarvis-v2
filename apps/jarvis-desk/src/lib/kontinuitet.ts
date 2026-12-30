import type { KontinuitetFlade, KontinuitetJob, KontinuitetLevering } from './apiCentral'

/** Rene formatteringsregler for kontinuitets-fladen. Det der ikke er målt står som «umålt» — aldrig som 0. */

export function formatAlder(sekunder: number | null | undefined): string {
  if (typeof sekunder !== 'number') return 'umålt'
  if (sekunder < 90) return `${Math.floor(sekunder)} s`
  if (sekunder < 5400) return `${Math.floor(sekunder / 60)} min`
  return `${(sekunder / 3600).toFixed(1)} t`
}

export type Tone = 'ok' | 'advarsel' | 'daarlig' | 'umaalt'

export function jobVisning(job: KontinuitetFlade['runtime']): { tekst: string; tone: Tone } {
  if (!job || 'measured' in job) return { tekst: 'Jobbet har intet hjerteslag (aldrig kørt, eller umålt).', tone: 'umaalt' }
  const j = job as KontinuitetJob
  const alder = `sidste tick for ${formatAlder(j.age_s)} siden · ${j.ticks} tick siden start`
  if (j.stale) return { tekst: `Jobbet står stille — ${alder}.`, tone: 'daarlig' }
  if (j.error) return { tekst: `Jobbet fejler (${j.error}) — ${alder}.`, tone: 'daarlig' }
  if (j.status === 'disabled') return { tekst: `Indtagelsen er slukket — ${alder}.`, tone: 'advarsel' }
  return { tekst: `Jobbet kører — ${alder}.`, tone: 'ok' }
}

export function leveringVisning(l: KontinuitetLevering | undefined): { tekst: string; tone: Tone } {
  if (!l || l.measured === false) return { tekst: 'Umålt', tone: 'umaalt' }
  const del = `${l.pending ?? 0} ventende · ${l.lost ?? 0} tabt`
  if (l.stale) return { tekst: `${del} — FORÆLDET (jobbet står stille)`, tone: 'daarlig' }
  if (l.degraded) return { tekst: `${del} — nedsat`, tone: 'advarsel' }
  return { tekst: del, tone: 'ok' }
}

export function kildeLinje(k: { last_good: string | null; age_s: number | null; enabled: boolean }): string {
  if (!k.last_good) return 'ingen god opdatering'
  return `${k.last_good} · ${formatAlder(k.age_s)} siden`
}

/** Hvorfor fladen ikke viser tal: en klar forklaring pr. status i stedet for en tom tabel. */
export function statusForklaring(f: KontinuitetFlade): string | null {
  switch (f.status) {
    case 'ok': return null
    case 'not_started': return 'Kontinuitetslageret findes ikke endnu — jobbet har aldrig kørt.'
    case 'refresh_pending': return 'En rettighedsændring afventer genberegning — gamle tal vises ikke.'
    case 'empty': return 'Lageret findes, men der er endnu ikke publiceret en revision.'
    case 'unavailable': return `Fladen kunne ikke læses${f.reason ? ` (${f.reason})` : ''}.`
    default: return `Ukendt status: ${f.status}`
  }
}
