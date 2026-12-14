/**
 * VISUEL PRØVE af acceptkandidaten (tag `accept-kandidat-rundeidentitet`, c17f02ecf). Rører ikke produktionen: en separat vite-server, ingen backend.
 * Samme produktionsvej som harnessen: SSE-events → streamReducer → MessageRow presentation="code" (rundelinjer, synteser, fold, ordanimation).
 * Pacer: H 80 % (kandidaten), Main Code-standard (reference) eller Chat Mode-hook. Hver kørsel genindlæser siden (frisk tilstand).
 */
import './proeve-indstillinger'
import './kontinuitet'
import { SCENARIER } from './scenarier.mjs'

const q = new URLSearchParams(location.search)
const pace = q.get('pace') ?? 'h80'
const crossfade = q.get('crossfade') === 'organisk' ? 'organisk' : 'original'
const scen = q.get('kor') ?? ''
const mk = (tag: string, props: Record<string, string> = {}, tekst = '') => Object.assign(document.createElement(tag), props, tekst ? { textContent: tekst } : {})
const bar = mk('div')
bar.style.cssText = 'position:sticky;top:0;z-index:50;display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 12px;background:#14161a;color:#cfd3da;font:13px system-ui;border-bottom:1px solid #2a2e36'
const sel = (id: string, vals: [string, string][], valgt: string) => {
  const s = document.createElement('select'); s.id = id; s.style.cssText = 'background:#1f2329;color:#e6e8ec;border:1px solid #363b45;border-radius:6px;padding:4px 6px'
  vals.forEach(([v, t]) => s.append(Object.assign(mk('option', { value: v }, t), { selected: v === valgt })))
  return s
}
const sScen = sel('scen', Object.entries(SCENARIER).map(([k, v]) => [k, (v as { titel: string }).titel] as [string, string]), scen || 'lang-agentisk')
const sPace = sel('pace', [['h80', 'H 80 % (kandidat)'], ['code', 'Main Code-standard (reference)'], ['chat', 'Chat Mode-hook (reference)']], pace)
const sCross = sel('crossfade', [['original', 'Crossfade: original'], ['organisk', 'Crossfade: finjusteret']], crossfade)
const knap = mk('button', {}, scen ? '↻ Afspil igen' : '▶ Afspil')
knap.style.cssText = 'background:#2f6fed;color:#fff;border:0;border-radius:6px;padding:6px 12px;cursor:pointer'
const info = mk('span', {}, 'Kandidat c17f02ecf · ingen backend · ingen produktion berørt')
info.style.opacity = '.7'
bar.append('Scenarie', sScen, 'Pacer', sPace, sCross, knap, info)
document.getElementById('kontrol')!.append(bar)
const kor = () => { const u = new URL(location.href); u.search = `?pace=${sPace.value}&crossfade=${sCross.value}&rk=1&laes=1&kor=${sScen.value}&h=${Math.max(420, innerHeight - 90)}&hist=0`; location.href = u.toString() }
knap.onclick = kor
if (scen && SCENARIER[scen]) {
  const w = window as unknown as { __spil: (s: unknown) => Promise<string> }
  const klar = (): Promise<void> => (document.getElementById('scroll') ? Promise.resolve() : new Promise<void>((r) => setTimeout(r, 50)).then(klar))
  void klar().then(() => w.__spil(SCENARIER[scen]!.script)).then(() => { info.textContent = 'Turen er færdig. Vælg et scenarie og afspil igen.' })
}
