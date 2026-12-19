// Delt katalog (ét eksempel pr. type) til browser-målingen e1. Kopi af lukning-d6-testens KATALOG.
export const KATALOG: Record<string, unknown> = {
  box: { type: 'box', title: 'Samling', children: [{ type: 'stats', title: 'Indre', items: [{ label: 'a', value: '1' }] }, { type: 'callout', tone: 'info', title: 'Note', body: 'Tekst' }] },
  callout: { type: 'callout', tone: 'warning', title: 'Pas på', body: 'Noget vigtigt' },
  stats: { type: 'stats', title: 'Tal', items: [{ label: 'Fart', value: '42' }] },
  timeline: { type: 'timeline', title: 'Plan', items: [{ title: 'Byg', status: 'current' }, { title: 'Test', status: 'next' }] },
  comparison: { type: 'comparison', title: 'Valg', columns: ['A', 'B'], rows: [{ label: 'Pris', values: ['1', '2'] }] },
  choices: { type: 'choices', title: 'Vælg', options: [{ label: 'Ja', prompt: 'ja tak' }, { label: 'Nej', prompt: 'nej tak' }] },
  control: { type: 'control', title: 'Kapacitet', fields: [{ kind: 'slider', bind: 'timer', label: 'Timer', min: 1, max: 24, step: 1, value: 8 }] },
  keyvalue: { type: 'keyvalue', title: 'Fakta', items: [{ key: 'By', value: 'Aarhus' }] },
  progress: { type: 'progress', title: 'Status', items: [{ label: 'Bygning', value: 3, max: 10 }] },
  quote: { type: 'quote', title: 'Citat', text: 'Hej verden', source: 'Kilde', href: '' },
  code: { type: 'code', title: 'Kode', path: 'a.ts', language: 'ts', code: 'const a = 1', start: 1 },
  tabs: { type: 'tabs', title: 'Faner', tabs: [{ label: 'Et', children: [{ type: 'stats', title: 'S1', items: [{ label: 'x', value: '1' }] }] }, { label: 'To', children: [{ type: 'stats', title: 'S2', items: [{ label: 'y', value: '2' }] }] }, { label: 'Tre', children: [{ type: 'callout', tone: 'info', title: 'C3', body: 'b' }] }] },
  table: { type: 'table', title: 'Tabel', columns: ['Navn', 'Tal'], rows: [['b', '10'], ['a', '9']] },
  chart: { type: 'chart', title: 'Graf', kind: 'bar', labels: ['man', 'tir'], series: [{ name: 'Salg', values: [3, 5] }] },
  form: { type: 'form', title: 'Formular', fields: [{ kind: 'slider', bind: 'n', label: 'Antal', min: 1, max: 10, step: 1, value: 2 }, { kind: 'select', bind: 'v', label: 'Vej', options: ['A', 'B'], value: 'A' }, { kind: 'toggle', bind: 'k', label: 'Kode', value: false }] },
  tree: { type: 'tree', title: 'Struktur', items: [{ name: 'src', kind: 'dir', depth: 0, note: '' }, { name: 'a.ts', kind: 'file', depth: 1, note: 'ny' }] },
  diff: { type: 'diff', title: 'Ændring', path: 'a.ts', old: 'a', new: 'b' },
  'leverance-status': { type: 'leverance-status', title: 'Leverance', items: [{ label: 'Rapport', status: 'leveret', bevis: 'fil:1' }] },
  location: { type: 'location', title: 'Her', address: 'København', latitude: 55.6, longitude: 12.5 },
  gauge: { type: 'gauge', title: 'Kvote', items: [{ label: 'Ugen', value: 79, max: 100 }] },
  heatmap: { type: 'heatmap', title: 'Cache-hit', xLabels: ['00', '06', '12'], rows: [{ label: 'man', values: [10, 40, 90] }, { label: 'tir', values: [5, null, 70] }] },
  board: { type: 'board', title: 'Opgaver', columns: [{ label: 'paused', items: [{ title: 'Kortlæg' }] }, { label: 'failed', items: [{ title: 'Dyk' }] }, { label: 'pending', items: [{ title: 'Test' }] }] },
}

export const HELE_KATALOG: Record<string, unknown> = {
  ...KATALOG,
  tool: { type: 'tool', title: 'Kør rapport', label: 'Kør', tool: 'rapport.koer', arguments: {} },
  html: { type: 'html', title: 'Rapport', html: '<p>x</p>' },
  scene: { type: 'scene', title: 'Energi', fields: [{ kind: 'slider', bind: 'e', label: 'Effekt', min: 0, max: 100, step: 5, value: 40 }], elements: [{ kind: 'rect', x: 10, y: 60, w: '{e * 0.8}', h: '{e / 2}', hue: 200, opacity: 0.5 }] },
}
