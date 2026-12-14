/// <reference types="vite/client" />
/**
 * Visuel måle-harness (9/12-2026). Monterer de FAKTISKE flader uden API, så
 * et screenshot viser hvad brugeren ser — ikke hvad en komponenttest påstår.
 * Bruges kun af scripts/visual-shots.mjs; bygges aldrig ind i dist.
 */
import { createRoot } from 'react-dom/client'
import './styles/tokens.css'
import './styles/chat-flow.css'
import './styles/app.css'
import {
  FladeApiContext,
  FladeKontrolContext,
  FladePraesentationContext,
  NativeRichBlock,
} from './components/rich/NativeRichBlock'

const soejler = JSON.stringify({
  type: 'chart',
  title: 'Requests pr. dag',
  kind: 'bar',
  labels: ['man', 'tir', 'ons', 'tor', 'fre', 'lør', 'søn'],
  series: [{ name: 'Kald', values: [1240, 1870, 1520, 2100, 1780, 640, 420] }],
})

const linje = JSON.stringify({
  type: 'chart',
  title: 'Cache-hit over tid',
  kind: 'line',
  labels: ['u40', 'u41', 'u42', 'u43', 'u44', 'u45'],
  series: [
    { name: 'primary', values: [68, 71, 70, 73, 72, 74] },
    { name: 'ollama', values: [8, 9, 9, 11, 10, 12] },
  ],
})

const kort = JSON.stringify({
  type: 'stats',
  title: 'Målt i dag',
  items: [
    { label: 'Kald', value: '1 240' },
    { label: 'Cache-hit', value: '72 %' },
    { label: 'Fejl', value: '0' },
  ],
})

const kontrol = JSON.stringify({
  type: 'control',
  title: 'Belastning',
  fields: [
    { kind: 'slider', bind: 'antal', label: 'Antal', min: 0, max: 100, step: 1, value: 42 },
    { kind: 'text', text: 'Lokal state — røres uden at noget sendes.' },
  ],
})

const callout = JSON.stringify({
  type: 'callout',
  tone: 'warning',
  title: 'Bemærk',
  body: 'Disk fyldt 88 % på /media/projects.',
})

const tabel = JSON.stringify({
  type: 'table',
  title: 'Seneste kald',
  columns: ['Lane', 'Model', 'ms'],
  rows: [
    ['primary', 'deepseek-v4', '1240'],
    ['ollama', 'gemma4', '880'],
    ['cheap', 'qwen', '420'],
  ],
})

const keyvalue = JSON.stringify({
  type: 'keyvalue',
  title: 'Detaljer',
  items: [
    { key: 'Commit', value: '3c9fb3bd1' },
    { key: 'Branch', value: 'visual-polish-0.6.553' },
    { key: 'Status', value: 'grøn' },
  ],
})

const brikker: Array<[string, string]> = [
  ['stats', kort],
  ['chart-bar', soejler],
  ['chart-line', linje],
  ['control', kontrol],
  ['callout', callout],
  ['table', tabel],
  ['keyvalue', keyvalue],
]

createRoot(document.getElementById('root')!).render(
  <FladeApiContext.Provider value={{ apiBaseUrl: 'http://127.0.0.1:1', authToken: 'x' }}>
    <FladeKontrolContext.Provider value>
      <div className="visual-ramme">
        {brikker.map(([navn, kode], i) => (
          <section key={navn} data-flade={navn}>
            <FladePraesentationContext.Provider
              value={{ sessionId: 'vis', beskedId: `m${i}`, instans: '0' }}
            >
              <NativeRichBlock code={kode} />
            </FladePraesentationContext.Provider>
          </section>
        ))}
      </div>
    </FladeKontrolContext.Provider>
  </FladeApiContext.Provider>,
)
