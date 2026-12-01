/**
 * Sammenholder en optaget SSE-v2-trace (reducer, live) med den persisterede besked (foldToolResults): runde pr. blok, struktur og nøgler.
 * Kør fra apps/jarvis-desk: npx vite-node ../../docs/audits/data/2026-12-01-server-trace/trace_compare.mts <run-mappe>
 */
import { readFileSync, existsSync } from 'node:fs'
import { initialStreamState, streamReducer } from '../../../../apps/jarvis-desk/src/lib/streamReducer'
import { foldToolResults } from '../../../../apps/jarvis-desk/src/lib/foldToolResults'
import { opdel, opdelArbejdsrunder } from '../../../../apps/jarvis-desk/src/lib/raekkeModel'
import { rundeTilstande, tildelRunder } from '../../../../apps/jarvis-desk/src/lib/rundeModel'
const dir = process.argv[2]!
const events = readFileSync(`${dir}/sse_v2.jsonl`, 'utf-8').trim().split('\n').flatMap((l) => {
  const m = /^event:\s*(\S+)\ndata:\s*(.+)/s.exec(JSON.parse(l).raw)
  return m && m[1] !== 'ping' ? [JSON.parse(m[2]!)] : []
})
let s = initialStreamState()
const stater: string[] = []
for (const ev of events) { s = streamReducer(s, ev); if (ev.type === 'system_event' && ev.kind === 'round_start') stater.push(ev.payload.round_key.slice(-9)) }
const live = s.blocks.filter(Boolean) as any[]
const kort = (b: any) => `${b.type}${b.type === 'text' ? `(${b.phase ?? '?'})` : ''}`
const nok = (bl: any[]) => tildelRunder(bl).map((t) => (t ? t.noegle.slice(-9) : null))
const struktur = (bl: any[]) => opdelArbejdsrunder(opdel(bl, true, false, true).arbejde, true).map((x) => x.slags === 'runde' ? `runde[${x.elementer.map((e) => (e.slags === 'blok' ? e.blok.type : e.slags)).join(',')}]` : x.slags)
console.log('round_start (i rækkefølge):', stater.join(', '))
console.log('LIVE   blokke  :', live.map(kort).join(' | '))
console.log('LIVE   runder  :', nok(live).join(' | '))
console.log('LIVE   struktur:', struktur(live).join(' | '))
console.log('LIVE   tilstand:', rundeTilstande(live, false).map((r) => `${r.noegle.slice(-9)}{mek:${r.mekaniskFaerdig},tænk:${r.taenkerUnderVejs},afbr:${r.afbrudt}}`).join(' '))
if (existsSync(`${dir}/persisteret.json`)) {
  const msgs = JSON.parse(readFileSync(`${dir}/persisteret.json`, 'utf-8')) as any[]
  const a = msgs.filter((m) => m.role === 'assistant' && Array.isArray(m.content_json)).at(-1)
  const per = foldToolResults(a.content_json) as any[]
  console.log('GEMT   blokke  :', per.map(kort).join(' | '))
  console.log('GEMT   runder  :', nok(per).join(' | '))
  console.log('GEMT   struktur:', struktur(per).join(' | '))
  const strip = (x: (string | null)[]) => x.filter((v) => v !== null)
  const lk = strip(nok(live.filter((b) => b.type !== 'progress'))), pk = strip(nok(per.filter((b) => b.type !== 'progress')))
  console.log('LIVE = GEMT (runde pr. blok, uden progress):', JSON.stringify(lk) === JSON.stringify(pk) ? 'JA' : 'NEJ')
  console.log('LIVE = GEMT (struktur, med progress):', JSON.stringify(struktur(live)) === JSON.stringify(struktur(per)) ? 'JA' : 'NEJ', '(det gemte `progress`-spor findes ikke live)')
  console.log('LIVE = GEMT (struktur, uden progress):', JSON.stringify(struktur(live)) === JSON.stringify(struktur(per.filter((b) => b.type !== 'progress'))) ? 'JA' : 'NEJ')
}
