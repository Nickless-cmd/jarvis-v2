/**
 * PACER-LAB — visuel afprøvning. Samme leveringsplan, samme tekst, side om side:
 *   · KONTROL (Soft uændret), kandidater (candidates.mjs) og Chat Mode (den RIGTIGE hook, uændret).
 * Alle kolonner modtager ens tegn på samme tidspunkt. Intet her er produktion; det er et sted at SE rytmen.
 *
 *   npx vite --port 5391 --strictPort  →  /src/harness/pacer-isolation/pacer-lab.html
 *
 * Kolonnerne drives af hookens egen løkke (rAF + `advance`), som `usePacedBlocks` på Soft-branchen.
 * Forsinkelsen vises som alderen på det ældste endnu ikke viste tegn.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { useChatPacedBlocks } from '../../lib/useChatPacedBlocks'
import type { ContentBlock } from '../../lib/sseProtocol'
import { advance, startClock, KATALOG, type Clock } from './candidates.mjs'
import { KANDIDAT_PLANER } from './schedules.mjs'

const ORD = 'agenten læser filen og retter fejlen i den fælles model så målingen kan sammenlignes mellem kørslerne uden at pacen ændrer sig undervejs '
const tekstAf = (n: number) => ORD.repeat(Math.ceil(n / ORD.length) + 1).slice(0, n)
const STANDARD = ['K', 'SP06-f06', 'SP06+G06', 'SP10+R1+G06', 'SP03-t05-f06']
type Levering = { t: number; kum: number }

function useKandidat(cfgNavn: string, kum: number, kørsel: number) {
  const [shown, setShown] = useState(0)
  const st = useRef({ clock: startClock() as Clock, shown: 0, aktiv: false, kum: 0, kørsel: -1, rate: 48 })
  st.current.kum = kum
  if (st.current.kørsel !== kørsel) { st.current = { clock: startClock(), shown: 0, aktiv: false, kum: 0, kørsel, rate: 48 }; if (shown !== 0) setShown(0) }
  useEffect(() => {
    const s = st.current
    if (s.aktiv || s.shown >= kum) return
    s.aktiv = true
    s.clock.lastFrame = performance.now()
    const tik = (now: number) => {
      const cur = st.current
      if (cur.kørsel !== kørsel) return
      const o = advance(KATALOG[cfgNavn] ?? {}, cur.clock, now, cur.kum, cur.shown)
      cur.clock = o.clock; cur.shown += o.step; cur.rate = o.clock.rate
      if (o.step > 0) setShown(cur.shown)
      if (cur.shown < cur.kum) requestAnimationFrame(tik); else cur.aktiv = false
    }
    requestAnimationFrame(tik)
  }, [kum, cfgNavn, kørsel])
  return { shown, rate: st.current.rate }
}

function Kolonne({ titel, vist, rate, leverede, levering, nu }: { titel: string; vist: number; rate: number; leverede: number; levering: Levering[]; nu: number }) {
  const ventende = leverede - vist
  const aeldste = ventende > 0 ? nu - (levering.find((l) => l.kum >= vist + 1)?.t ?? nu) : 0
  return (
    <div style={{ flex: '1 1 0', minWidth: 190, padding: 8, borderRight: '1px solid #2a2c33' }}>
      <div style={{ font: '600 12px ui-monospace,monospace', color: titel.startsWith('Chat') ? '#8fd18f' : titel === 'K (kontrol)' ? '#e0b060' : '#8fb8ff' }}>{titel}</div>
      <div style={{ font: '11px ui-monospace,monospace', color: '#9aa', margin: '2px 0 6px' }}>tempo {Math.round(rate)} tegn/s · venter {ventende} · ældste {Math.round(aeldste)} ms</div>
      <div style={{ font: '14px/1.55 system-ui', whiteSpace: 'pre-wrap', wordBreak: 'break-word', height: 330, overflow: 'hidden' }}>{tekstAf(leverede).slice(0, vist)}</div>
    </div>
  )
}

function ChatKolonne({ leverede, kørsel, ...rest }: { leverede: number; kørsel: number; levering: Levering[]; nu: number }) {
  const blocks = useMemo<ContentBlock[]>(() => (leverede ? [{ type: 'text', text: tekstAf(leverede), phase: 'commentary' }] : []), [leverede])
  const out = useChatPacedBlocks(blocks, { live: true, finalAnswerStarted: true, paceAllText: true, runId: `lab-${kørsel}` })
  const vist = out.reduce((s, b) => s + (b.type === 'text' ? b.text.length : 0), 0)
  return <Kolonne titel="Chat Mode (reference)" vist={vist} rate={0} leverede={leverede} {...rest} />
}
function KandidatKolonne({ navn, leverede, kørsel, ...rest }: { navn: string; leverede: number; kørsel: number; levering: Levering[]; nu: number }) {
  const { shown, rate } = useKandidat(navn, leverede, kørsel)
  return <Kolonne titel={navn === 'K' ? 'K (kontrol)' : navn} vist={shown} rate={rate} leverede={leverede} {...rest} />
}

function Lab() {
  const planNavne = Object.keys(KANDIDAT_PLANER)
  const [plan, setPlan] = useState(planNavne.find((n) => n.startsWith('agentisk tur, kort-form')) ?? planNavne[0]!)
  const [valgt, setValgt] = useState<string[]>(STANDARD)
  const [kørsel, setKørsel] = useState(0)
  const [leverede, setLeverede] = useState(0)
  const [nu, setNu] = useState(0)
  const [levering, setLevering] = useState<Levering[]>([])
  const start = useRef(0)
  useEffect(() => {
    if (kørsel === 0) return
    const p = KANDIDAT_PLANER[plan]!.plan
    let kum = 0
    const liste = p.map(([t, n]) => ({ t, kum: (kum += n) }))
    setLevering(liste); setLeverede(0)
    start.current = performance.now()
    const timere = liste.map((l, i) => window.setTimeout(() => setLeverede(l.kum), p[i]![0]))
    const ur = window.setInterval(() => setNu(performance.now() - start.current), 100)
    return () => { timere.forEach(clearTimeout); clearInterval(ur) }
  }, [kørsel, plan])
  return (
    <div style={{ padding: 12, font: '13px system-ui' }}>
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', marginBottom: 8 }}>
        <select value={plan} onChange={(e) => setPlan(e.target.value)} style={{ background: '#1d1f25', color: '#eee', padding: 4 }}>{planNavne.map((n) => <option key={n}>{n}</option>)}</select>
        <button onClick={() => setKørsel((k) => k + 1)} style={{ padding: '4px 14px' }}>Afspil</button>
        <span style={{ color: '#9aa' }}>{(nu / 1000).toFixed(1)} s · leveret {leverede} tegn</span>
      </div>
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 8, color: '#9aa' }}>
        {Object.keys(KATALOG).filter((n) => ['K', 'SP03', 'SP06', 'SP10', 'SP06-f03', 'SP06-f06', 'SP06-t05-f06', 'SP03-t05-f06', 'SP06+G06', 'SP10+R1+G06', 'M4+R2+G06', 'K+G06'].includes(n)).map((n) => (
          <label key={n}><input type="checkbox" checked={valgt.includes(n)} onChange={(e) => setValgt((v) => e.target.checked ? [...v, n] : v.filter((x) => x !== n))} /> {n}</label>
        ))}
      </div>
      <div style={{ display: 'flex', border: '1px solid #2a2c33' }}>
        <ChatKolonne key={`chat-${kørsel}`} leverede={leverede} kørsel={kørsel} levering={levering} nu={nu} />
        {valgt.map((n) => <KandidatKolonne key={`${n}-${kørsel}`} navn={n} leverede={leverede} kørsel={kørsel} levering={levering} nu={nu} />)}
      </div>
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<Lab />)
