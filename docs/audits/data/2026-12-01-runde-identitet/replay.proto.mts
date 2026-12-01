/**
 * NEGATIV KONTROL: er «runde = 1 + antal round_complete før blokken» robust mod afbrydelse, manglende round_complete og replay?
 * Samme frames som `../2026-12-01-runde-kaede/wire.json` (serverens translate_to_v2), kørt gennem klientens rigtige reducer.
 * Kør fra apps/jarvis-desk: npx vite-node ../../docs/audits/data/2026-12-01-runde-identitet/replay.proto.mts
 */
import { readFileSync } from 'node:fs'
import { initialStreamState, streamReducer } from '../../../../apps/jarvis-desk/src/lib/streamReducer'
const wire = JSON.parse(readFileSync(new URL('./wire.json', import.meta.url), 'utf-8')) as Record<string, any[]>
const frames = wire[Object.keys(wire)[0]!]!
const rundeOrdinaler = (evs: any[], taelAlt: boolean) => {
  let s = initialStreamState(); let lukkede = 0; const ids = new Set<string>()
  for (const ev of evs) {
    s = streamReducer(s, ev)
    if (ev.type === 'system_event' && ev.kind === 'round_complete') {
      const nyt = !ids.has(ev.payload.round_id); ids.add(ev.payload.round_id)
      if (taelAlt || nyt) lukkede++ // taelAlt = naiv optælling; ellers dedup på round_id (som en reparation ville gøre)
    }
  }
  return lukkede
}
const uden = frames.filter((e: any) => !(e.type === 'system_event' && e.kind === 'round_complete' && e.payload.round_id === 'c0'))
const afbrudt = frames.slice(0, frames.findIndex((e: any) => e.type === 'content_block_start' && e.content_block?.id === 'c1') + 1)
console.log('normal                         :', rundeOrdinaler(frames, true), 'lukkede runder (rigtigt: 2)')
console.log('replay (frames to gange)       :', rundeOrdinaler([...frames, ...frames], true), '← naiv optælling tæller replay som nye runder')
console.log('replay, dedup på round_id      :', rundeOrdinaler([...frames, ...frames], false), '(kræver at round_id findes og bevares; reduceren kasserer det i dag)')
console.log('round_complete c0 mangler      :', rundeOrdinaler(uden, true), '← runde 1 lukkes aldrig; c1 havner i runde 1')
console.log('afbrudt midt i runde 2         :', rundeOrdinaler(afbrudt, true), '(runde 2 er åben; ingen frame siger at den er afbrudt)')
