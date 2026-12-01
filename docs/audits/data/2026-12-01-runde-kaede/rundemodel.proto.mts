/**
 * MÅLING (ingen implementering): kan en blok få sin runde ved ANKOMST, kun ud fra runtime-signaler der allerede findes på ledningen?
 * Frames fra serverens egen `translate_to_v2` (wire.py) køres gennem klientens rigtige `streamReducer`; en kandidatregel
 * tildeler hver blok en runde-ordinal efter hver frame. Vi tjekker (a) om en blok nogensinde skifter runde efter at være tildelt, og
 * (b) hvad den nuværende model (opdelArbejdsrunder) siger efter hver frame.
 */
import { readFileSync } from 'node:fs'
import { initialStreamState, streamReducer } from '../../../../apps/jarvis-desk/src/lib/streamReducer'
import { opdel, opdelArbejdsrunder } from '../../../../apps/jarvis-desk/src/lib/raekkeModel'
const wire = JSON.parse(readFileSync(new URL('./wire.json', import.meta.url), 'utf-8')) as Record<string, any[]>
const kort = (b: any) => b.type === 'tool_use' ? `kald:${b.id}` : b.type === 'thinking' ? 'tænk' : b.type === 'text' ? `tekst(${b.phase ?? '?'}${b.delivery ? ',lev' : ''})` : b.type
for (const [navn, frames] of Object.entries(wire)) {
  console.log('\n## ' + navn)
  let state = initialStreamState()
  const lukkede: number[] = [] // blokindeks for sidste kald i hver lukket runde (fra round_complete)
  const tildelt = new Map<string, number>(); const skift: string[] = []
  frames.forEach((ev, n) => {
    state = streamReducer(state, ev)
    if (ev.type === 'system_event' && ev.kind === 'round_complete') {
      const ids = (ev.payload.tool_use_ids as string[])
      const idx = state.blocks.map((b: any, i: number) => (b?.type === 'tool_use' && ids.includes(b.id) ? i : -1)).filter((i: number) => i >= 0)
      if (idx.length) lukkede.push(Math.max(...idx))
    }
    const runde = (i: number) => 1 + lukkede.filter((g) => g < i).length
    state.blocks.forEach((b: any, i: number) => {
      if (!b || b.type === 'tool_result') return
      const key = `${i}:${kort(b)}`, r = runde(i)
      if (tildelt.has(key) && tildelt.get(key) !== r) skift.push(`${key} ${tildelt.get(key)}→${r} @frame ${n}`)
      tildelt.set(key, r)
    })
  })
  const slut = state.blocks.map((b: any, i: number) => b && b.type !== 'tool_result' ? `${kort(b)}→R${1 + lukkede.filter((g) => g < i).length}` : '').filter(Boolean)
  console.log('  kandidatregel (slut): ' + slut.join(' | '))
  console.log('  blokke der skiftede runde efter tildeling: ' + (skift.length ? skift.join('; ') : 'ingen'))
  // Nuværende model, efter hvert prefix af blokkene (som transkriptet ville se dem uden gating)
  const fmt = (bl: any[]) => { const o = opdel(bl, true, false, true) as any
    return opdelArbejdsrunder(o.arbejde, true).map((s: any) => s.slags === 'runde' ? 'runde[' + s.elementer.map((e: any) => e.blok.type === 'tool_use' ? e.blok.id : e.blok.type === 'thinking' ? 'tænk' : '?').join(',') + ']' : s.slags).join(' | ') + '  ||svar: ' + (o.svarSektioner ?? []).map((s: any) => s.slags).join(',') }
  console.log('  nuværende model (slut): ' + fmt(state.blocks.filter((b: any) => b && b.type !== 'tool_result')))
}
