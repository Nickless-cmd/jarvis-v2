/** PTC → UI: de flader et MODELGENERERET program komponerede, tegnet af den
 * faktiske NativeRichBlock. Kilden er programmets eget output — ikke haandskrevet. */
import { createRoot } from 'react-dom/client'
import './styles/tokens.css'
import './styles/chat-flow.css'
import './styles/app.css'
import { NativeRichBlock } from './components/rich/NativeRichBlock'

const BLOKKE: string[] = [
  "{\"title\": \"MN-EIU — leverance\", \"items\": [{\"key\": \"Præsentationsklasse\", \"value\": \"indført\", \"detail\": \"barrieren kræver stadig read_only\"}, {\"key\": \"Merge-regressioner\", \"value\": \"0\", \"detail\": \"10 fundet, 10 rettet\"}, {\"key\": \"Frontend\", \"value\": \"npm ci\", \"detail\": \"1084 pakker, reproducerbart\"}, {\"key\": \"Vitest\", \"value\": \"950 grønne\", \"detail\": \"flade-komponenter\"}], \"type\": \"keyvalue\"}",
  "{\"title\": \"Bestillingen\", \"items\": [{\"label\": \"PTC → UI\", \"value\": 4, \"max\": 5, \"detail\": \"dette run er beviset\"}, {\"label\": \"Visuel redigering\", \"value\": 3, \"max\": 4}, {\"label\": \"Historik + rollback\", \"value\": 4, \"max\": 4}, {\"label\": \"Skabelon + eksport\", \"value\": 4, \"max\": 4}], \"type\": \"progress\"}"
]

createRoot(document.getElementById('root')!).render(
  <div style={{ maxWidth: 760, margin: '0 auto', padding: 24 }}>
    <h1 style={{ fontSize: 18, marginBottom: 16 }}>PTC → UI — komponeret af et program</h1>
    {BLOKKE.map((k, i) => (
      <div key={i} className="flade-ankomst" style={{ marginBottom: 20 }}>
        <NativeRichBlock code={k} />
      </div>
    ))}
  </div>,
)
