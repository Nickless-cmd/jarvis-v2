import { opdel, opdelArbejdsrunder } from '../../../../apps/jarvis-desk/src/lib/raekkeModel'
const tool = (id: string, rid?: string) => ({ type: 'tool_use', id, name: 'bash', input: {}, status: 'done', roundComplete: true, ...(rid ? { roundId: rid } : {}) }) as any
const think = (b: string) => ({ type: 'thinking', thinking: 'x', blokId: b, seconds: 1 }) as any
const txt = (b: string) => ({ type: 'text', text: 'syntese', blokId: b, phase: 'commentary', code_answer_protocol: 1 }) as any
const vis = (bl: any[]) => opdelArbejdsrunder(opdel(bl, true).arbejde, true).map((s: any) => s.slags === 'runde' ? 'runde[' + s.elementer.map((e: any) => e.blok.type === 'tool_use' ? 'tool:' + e.blok.id : e.blok.type === 'thinking' ? 'tænk:' + e.blok.blokId : '?').join(',') + ']' : s.slags)
const cases: Record<string, any[]> = {
  'A: tool, tænk, tool (ingen tekst imellem)': [tool('A'), think('b1'), tool('B')],
  'A med roundId (som reduceren IKKE sætter)': [tool('A', 'ra'), think('b1'), tool('B', 'rb')],
  'B: tool, tænk, tekst, tool': [tool('A'), think('b1'), txt('b2'), tool('B')],
  'C: tænk, tekst, tænk, tool': [think('b0'), txt('b1'), think('b2'), tool('A')],
  'D: tool A, tool B (to runder, ingen tekst)': [tool('A'), tool('B')],
  'D med roundId': [tool('A', 'ra'), tool('B', 'rb')],
}
for (const [k, v] of Object.entries(cases)) {
  const trin = v.map((_, i) => vis(v.slice(0, i + 1)).join(' | '))
  console.log(k); trin.forEach((t, i) => console.log(`   efter blok ${i + 1}: ${t}`))
}
