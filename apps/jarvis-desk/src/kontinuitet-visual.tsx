/// <reference types="vite/client" />
/**
 * Visuel måle-harness for Kontinuitet i Systemstatus. Monterer den FAKTISKE komponent uden API: fetch besvares
 * pr. «server» (apiBaseUrl), så tre tilstande står ved siden af hinanden. Bruges kun til screenshots; bygges
 * aldrig ind i dist.
 */
import { createRoot } from 'react-dom/client'
import './styles/tokens.css'
import './styles/chat-flow.css'
import './styles/app.css'
import { Kontinuitet } from './components/cowork/Kontinuitet'

const OK = {
  status: 'ok', revision: 4, age_s: 30,
  sources: [
    { source: 'bridge', last_good: null, age_s: null, enabled: false },
    { source: 'heartbeat', last_good: '2026-12-29T14:27:00Z', age_s: 180, enabled: true },
  ],
  coverage: { gaps: 2, open: 1 }, obligations: [{ ref: 't7', execution: 'completed', review: 'pending' }],
  omitted: { optional_groups: 3 },
  pending_delivery: { pending: 3, lost: 1, degraded: false, stale: true },
  runtime: { last_tick_at: '2026-12-29T14:12:00Z', age_s: 900, interval_s: 30, stale: true, status: 'ok', added: 0,
    error: null, ticks: 41, pending: 3, lost: 1, degraded: false, last_bus_id: 912 },
  sections: { handoff: { on: false, reason: 'flag_off' } },
  local_response: { available: false, reason: 'flag_off' }, time: { n: 0, measured: false },
}
const LEVENDE = {
  ...OK,
  pending_delivery: { pending: 0, lost: 0, degraded: false, stale: false },
  runtime: { ...OK.runtime, age_s: 12, stale: false },
}
const SERVERE: Record<string, unknown> = {
  'http://stille': OK, 'http://levende': LEVENDE, 'http://ny': { status: 'not_started', reason: 'no_store' },
}

window.fetch = (async (input: RequestInfo | URL) => {
  const url = new URL(typeof input === 'string' ? input : input instanceof URL ? input.href : input.url)
  return new Response(JSON.stringify(SERVERE[url.origin] ?? {}), { status: 200, headers: { 'content-type': 'application/json' } })
}) as typeof window.fetch

function Ramme({ titel, base }: { titel: string; base: string }) {
  return <section><h2>{titel}</h2><Kontinuitet config={{ apiBaseUrl: base, authToken: 't' }} /></section>
}

createRoot(document.getElementById('root')!).render(
  <div className="visual-ramme">
    <Ramme titel="Levende job" base="http://levende" />
    <Ramme titel="Job der står stille" base="http://stille" />
    <Ramme titel="Lager findes ikke endnu" base="http://ny" />
  </div>,
)
