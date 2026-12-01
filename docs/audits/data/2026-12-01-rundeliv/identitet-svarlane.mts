import { opdel, opdelArbejdsrunder } from '../../../../apps/jarvis-desk/src/lib/raekkeModel'
const tool = (id: string) => ({ type: 'tool_use', id, name: 'bash', input: {}, status: 'done', roundComplete: true }) as any
const think = (b: string) => ({ type: 'thinking', thinking: 'x', blokId: b, seconds: 1 }) as any
const txt = (b: string) => ({ type: 'text', text: 'syntese', blokId: b, phase: 'commentary', code_answer_protocol: 1 }) as any
const lbl = (e: any) => e.blok.type === 'tool_use' ? 't:' + e.blok.id : e.blok.type === 'thinking' ? 'k:' + e.blok.blokId : '?'
const vis = (bl: any[]) => { const o = opdel(bl, true, false, true) as any
  const ar = opdelArbejdsrunder(o.arbejde, true).map((s: any) => s.slags === 'runde' ? 'runde[' + s.elementer.map(lbl).join(',') + ']' : s.slags)
  const sv = (o.svarSektioner ?? []).map((s: any) => s.slags === 'runde' ? 'RUNDE[' + s.elementer.map(lbl).join(',') + ']' : s.slags)
  return `arbejde: ${ar.join(' | ') || '–'}   ||   svar: ${sv.join(' | ') || '–'}` }
const cases: Record<string, any[]> = {
  'tool, tekst, tænk': [tool('A'), txt('s0'), think('k1')],
  'tænk, tekst, tænk': [think('k0'), txt('s0'), think('k1')],
  'tænk, tekst, tænk, tekst': [think('k0'), txt('s0'), think('k1'), txt('s1')],
  'tool, tekst, tænk, tool': [tool('A'), txt('s0'), think('k1'), tool('B')],
}
for (const [k, v] of Object.entries(cases)) { console.log(k); v.forEach((_, i) => console.log(`   efter blok ${i + 1}: ${vis(v.slice(0, i + 1))}`)) }
