/**
 * PACER-LAB — vurdering af den faktiske visuelle oplevelse. Fem varianter side om side:
 *   Chat Mode             rigtig hook (`useChatPacedBlocks`, main), uændret
 *   Main Code-standard    rigtig hook (`usePacedBlocks`, main), uændret
 *   Soft (original)       `advanceCodePace`-motoren, bit-identisk med branchens kode (fidelitetstjekket)
 *   SP10+R1+G06 / +R2+G06 kandidaterne fra kandidat-forsøget (candidates.mjs)
 *
 * Alle fem får SAMME tekst (ægte Markdown), SAMME leveringsplan på SAMME tidspunkt, samme typografi og den
 * FAKTISKE `MarkdownRenderer` (med `bevarBlokke`, som Code Mode bruger). Pace-tempoet skrives som CSS-variable
 * på `.msg-jarvis-wrap` præcis som `MessageRow` gør, så ordenes fade følger hver variants eget tempo.
 *
 * Standard er BLIND: kolonnerne hedder A–E i tilfældig rækkefølge, og variantnavne og målinger er skjult.
 * Vurderingerne gemmes pr. variant, ikke pr. bogstav.
 *
 * Det er ikke produktion, og intet her ændrer produktionskode.
 */
import type React from 'react'
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '../../styles/tokens.css'
import '../../styles/app.css'
import '../../styles/liveness.css'
import '../../styles/raekkevisning.css'
import '../../styles/chat-reading.css'
import { MarkdownRenderer } from '../../components/rich/MarkdownRenderer'
import { SettingsProvider } from '../../contexts/SettingsContext'
import { useChatPacedBlocks } from '../../lib/useChatPacedBlocks'
import { usePacedBlocks } from '../../lib/usePacedBlocks'
import { fadeMsForRate, delayMsForFade } from '../../lib/paceFade'
import type { ContentBlock } from '../../lib/sseProtocol'
import { advance, startClock, KATALOG, type Clock } from './candidates.mjs'
import { LAB_SCENARIER, byggTekst, type Segment } from './lab.mjs'

document.documentElement.dataset.theme = 'dark'

type Id = 'chat' | 'code' | 'soft' | 'sp10r1' | 'sp10r2'
const VARIANTER: { id: Id; navn: string; kilde: string; cfg?: string }[] = [
  { id: 'chat', navn: 'Chat Mode', kilde: 'rigtig hook, useChatPacedBlocks (main)' },
  { id: 'code', navn: 'Main Code-standard', kilde: 'rigtig hook, usePacedBlocks (main)' },
  { id: 'soft', navn: 'Soft (original)', kilde: 'advanceCodePace-motor, bit-identisk', cfg: 'K' },
  { id: 'sp10r1', navn: 'SP10+R1+G06', kilde: 'kandidat', cfg: 'SP10+R1+G06' },
  { id: 'sp10r2', navn: 'SP10+R2+G06', kilde: 'kandidat', cfg: 'SP10+R2+G06' },
]
const BOGSTAVER = ['A', 'B', 'C', 'D', 'E']
type Levering = { t: number; kum: number }
interface Fælles { fuld: string; segmenter: Segment[]; leveret: number; alleLeveret: boolean; kørsel: number }

/** Fisher–Yates med Math.random; rækkefølgen huskes i sessionStorage så en genindlæsning ikke afslører den. */
function nyRækkefølge(): Id[] {
  const a = VARIANTER.map((v) => v.id)
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j]!, a[i]!] }
  try { sessionStorage.setItem('pacer-lab-raekkefoelge', JSON.stringify(a)) } catch { /* privat vindue */ }
  return a
}
function hentRækkefølge(): Id[] {
  try {
    const x = JSON.parse(sessionStorage.getItem('pacer-lab-raekkefoelge') ?? 'null') as Id[] | null
    if (x && x.length === 5 && VARIANTER.every((v) => x.includes(v.id))) return x
  } catch { /* ignorér */ }
  return nyRækkefølge()
}

// ───────────── Drivere: hver returnerer hvor mange tegn varianten har vist ─────────────
function useMotor(cfgNavn: string, leveret: number, kørsel: number, rateRef: { current: number }) {
  const [shown, setShown] = useState(0)
  const st = useRef({ clock: startClock() as Clock, shown: 0, aktiv: false, kum: 0, kørsel, død: false, raf: 0 })
  st.current.kum = leveret
  useEffect(() => () => { st.current.død = true; cancelAnimationFrame(st.current.raf) }, [])
  useEffect(() => {
    const s = st.current
    if (s.aktiv || s.shown >= leveret) return
    s.aktiv = true
    s.clock.lastFrame = performance.now()
    const tik = (now: number) => {
      const cur = st.current
      if (cur.død) return
      const o = advance(KATALOG[cfgNavn] ?? {}, cur.clock, now, cur.kum, cur.shown)
      cur.clock = o.clock; cur.shown += o.step; rateRef.current = o.clock.rate
      if (o.step > 0) setShown(cur.shown)
      if (cur.shown < cur.kum) cur.raf = requestAnimationFrame(tik); else cur.aktiv = false
    }
    s.raf = requestAnimationFrame(tik)
  }, [leveret, cfgNavn, rateRef])
  return shown
}

const tekstBlokke = (fuld: string, n: number): ContentBlock[] => (n > 0 ? [{ type: 'text', text: fuld.slice(0, n), phase: 'commentary' }] : [])
const længde = (b: ContentBlock[]) => b.reduce((s, x) => s + (x.type === 'text' ? x.text.length : 0), 0)

function ChatDriver(p: Fælles & { rateRef: { current: number }; children: (vist: number) => React.ReactElement }) {
  const blocks = useMemo(() => tekstBlokke(p.fuld, p.leveret), [p.fuld, p.leveret])
  const ud = useChatPacedBlocks(blocks, { live: true, finalAnswerStarted: true, paceAllText: true, runId: `lab-${p.kørsel}`, rateRef: p.rateRef })
  return p.children(længde(ud))
}
function CodeDriver(p: Fælles & { rateRef: { current: number }; children: (vist: number) => React.ReactElement }) {
  const blocks = useMemo(() => tekstBlokke(p.fuld, p.leveret), [p.fuld, p.leveret])
  const ud = usePacedBlocks(blocks, true, p.rateRef)
  return p.children(længde(ud))
}
function MotorDriver(p: Fælles & { cfg: string; rateRef: { current: number }; children: (vist: number) => React.ReactElement }) {
  return p.children(useMotor(p.cfg, p.leveret, p.kørsel, p.rateRef))
}

// ───────────── Visning: samme for alle fem ─────────────
function Visning({ vist, fælles, rateRef, vis, maal, levering, nu, etiket, vurdering, vurder }: {
  vist: number; fælles: Fælles; rateRef: { current: number }; vis: boolean; maal: boolean
  levering: Levering[]; nu: number; etiket: { bogstav: string; navn: string }; vurdering: number; vurder: (n: number) => void
}) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const klar = fælles.alleLeveret && vist >= fælles.leveret
  // Samme frame-løkke som MessageRow: tempoet bliver til ordfade via CSS-variable (ikke React-state).
  useEffect(() => {
    let raf = 0, sidst = -1
    const tik = () => {
      const el = wrapRef.current, rate = rateRef.current
      if (el && rate > 0) {
        const fade = Math.round(fadeMsForRate(rate))
        if (fade !== sidst) { sidst = fade; el.style.setProperty('--pace-fade-ms', `${fade}ms`); el.style.setProperty('--pace-delay-ms', `${Math.round(delayMsForFade(fade))}ms`) }
      }
      raf = requestAnimationFrame(tik)
    }
    raf = requestAnimationFrame(tik)
    return () => cancelAnimationFrame(raf)
  }, [rateRef])
  // Hold bunden, som transcript gør, men kun hvis man allerede står der.
  useLayoutEffect(() => {
    const el = scrollRef.current
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 120) el.scrollTop = el.scrollHeight
  }, [vist])
  const ventende = fælles.leveret - vist
  const ældste = ventende > 0 ? nu - (levering.find((l) => l.kum >= vist + 1)?.t ?? nu) : 0
  return (
    <div data-kolonne={etiket.bogstav} style={{ flex: '1 1 0', minWidth: 230, borderRight: '1px solid #2a2c33', display: 'flex', flexDirection: 'column' }}>
      <div style={{ padding: '6px 10px', borderBottom: '1px solid #2a2c33', font: '12px system-ui', display: 'flex', gap: 8, alignItems: 'baseline', flexWrap: 'wrap' }}>
        <b style={{ fontSize: 16 }} data-etiket>{etiket.bogstav}</b>
        {vis && <span data-navn style={{ color: '#e0b060' }}>{etiket.navn}</span>}
        <span style={{ marginLeft: 'auto' }}>
          <select aria-label={`Vurdering ${etiket.bogstav}`} value={vurdering} onChange={(e) => vurder(Number(e.target.value))} style={{ background: '#1d1f25', color: '#ddd' }}>
            <option value={0}>vurdér</option>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </span>
        {maal && <div data-maal style={{ width: '100%', color: '#9aa', font: '11px ui-monospace,monospace' }}>tempo {Math.round(rateRef.current)} tegn/s · venter {ventende} · ældste {Math.round(ældste)} ms</div>}
      </div>
      <div ref={scrollRef} data-scroll style={{ height: 'calc(100vh - 150px)', overflowY: 'auto', padding: '8px 12px' }}>
        <div className="msg-jarvis-wrap" ref={wrapRef}>
          <div className="raekkevisning">
            {fælles.segmenter.map((s, i) => {
              if (vist <= s.fra) return null
              const t = fælles.fuld.slice(s.fra, Math.min(s.til, vist))
              const md = <MarkdownRenderer text={t} streaming={!klar} hale={!klar} bevarBlokke blokId={`lab-${i}`} />
              return s.art === 'svar'
                ? <div key={i} className="rv-svar"><div className="rv-svar-tekst">{md}</div></div>
                : <div key={i} className="rv-mellem">{md}</div>
            })}
          </div>
        </div>
      </div>
    </div>
  )
}

function Kolonne({ id, fælles, ...rest }: { id: Id; fælles: Fælles; vis: boolean; maal: boolean; levering: Levering[]; nu: number; etiket: { bogstav: string; navn: string }; vurdering: number; vurder: (n: number) => void }) {
  const rateRef = useRef(0)
  const v = VARIANTER.find((x) => x.id === id)!
  const vis = (vist: number) => <Visning vist={vist} fælles={fælles} rateRef={rateRef} {...rest} />
  if (id === 'chat') return <ChatDriver {...fælles} rateRef={rateRef}>{vis}</ChatDriver>
  if (id === 'code') return <CodeDriver {...fælles} rateRef={rateRef}>{vis}</CodeDriver>
  return <MotorDriver {...fælles} cfg={v.cfg!} rateRef={rateRef}>{vis}</MotorDriver>
}

function Lab() {
  const [scenarieIx, setScenarieIx] = useState(0)
  const scenarie = LAB_SCENARIER[scenarieIx]!
  const { tekst: fuld, segmenter } = useMemo(() => byggTekst(scenarie), [scenarie])
  const [rækkefølge, setRækkefølge] = useState<Id[]>(hentRækkefølge)
  const [visNavne, setVisNavne] = useState(false)
  const [visMaal, setVisMaal] = useState(false)
  const [kørsel, setKørsel] = useState(0)
  const [leveret, setLeveret] = useState(0)
  const [alleLeveret, setAlleLeveret] = useState(false)
  const [levering, setLevering] = useState<Levering[]>([])
  const [nu, setNu] = useState(0)
  const [vurderinger, setVurderinger] = useState<Record<string, Record<string, number>>>({})
  const start = useRef(0)

  useEffect(() => {
    if (kørsel === 0) return
    let kum = 0
    const liste = scenarie.plan.map(([t, n]) => ({ t, kum: (kum += n) }))
    setLevering(liste); setLeveret(0); setAlleLeveret(false); setNu(0)
    start.current = performance.now()
    const timere = liste.map((l) => window.setTimeout(() => setLeveret(l.kum), l.t))
    timere.push(window.setTimeout(() => setAlleLeveret(true), (liste.at(-1)?.t ?? 0) + 5))
    const ur = window.setInterval(() => setNu(performance.now() - start.current), 100)
    return () => { timere.forEach(clearTimeout); clearInterval(ur) }
  }, [kørsel, scenarie])

  // Nulstil leveringstilstanden I SAMME batch som kørslen skifter. Ellers mounter kolonnerne med forrige kørsels fulde
  // tegntal og ser hele teksten som ét dump (fanget 1/12: kun første kørsel efter indlæsning var ren).
  const afspil = useCallback(() => { setLeveret(0); setAlleLeveret(false); setLevering([]); setNu(0); setKørsel((k) => k + 1) }, [])
  const stop = useCallback(() => setKørsel(0), [])
  useEffect(() => {
    const tast = (e: KeyboardEvent) => { if (e.code === 'Space' && !(e.target instanceof HTMLSelectElement)) { e.preventDefault(); afspil() } }
    window.addEventListener('keydown', tast)
    return () => window.removeEventListener('keydown', tast)
  }, [afspil])

  const vurder = (id: Id, n: number) => setVurderinger((v) => ({ ...v, [scenarie.navn]: { ...(v[scenarie.navn] ?? {}), [id]: n } }))
  const kopier = () => {
    const ud = { rækkefølge: rækkefølge.map((id, i) => ({ bogstav: BOGSTAVER[i], variant: VARIANTER.find((v) => v.id === id)!.navn })), vurderinger }
    void navigator.clipboard?.writeText(JSON.stringify(ud, null, 2))
  }
  const fælles: Fælles = { fuld, segmenter, leveret, alleLeveret, kørsel }
  const knap = { padding: '4px 12px' } as const

  return (
    <SettingsProvider initialConfig={{ apiBaseUrl: '', authToken: null }}>
      <div style={{ font: '13px system-ui', color: '#e6e6e6', background: 'var(--bg, #15161a)', minHeight: '100vh' }}>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', padding: '8px 12px', borderBottom: '1px solid #2a2c33' }}>
          <select aria-label="Scenarie" value={scenarieIx} onChange={(e) => { setScenarieIx(Number(e.target.value)); setKørsel(0) }} style={{ background: '#1d1f25', color: '#eee', padding: 4 }}>
            {LAB_SCENARIER.map((s, i) => <option key={s.navn} value={i}>{s.navn}</option>)}
          </select>
          <button onClick={afspil} style={knap}>{kørsel === 0 ? 'Afspil alle' : 'Gentag sekvensen'}</button>
          <button onClick={stop} style={knap}>Stop</button>
          <button onClick={() => { setRækkefølge(nyRækkefølge()); setVisNavne(false) }} style={knap}>Ny blind rækkefølge</button>
          <label><input type="checkbox" checked={visNavne} onChange={(e) => setVisNavne(e.target.checked)} /> Vis variantnavne</label>
          <label><input type="checkbox" checked={visMaal} onChange={(e) => setVisMaal(e.target.checked)} /> Vis målinger</label>
          <button onClick={kopier} style={knap}>Kopiér vurderinger</button>
          <span style={{ color: '#9aa' }}>{kørsel ? `${(nu / 1000).toFixed(1)} s · leveret ${leveret} tegn` : 'mellemrum starter'}</span>
        </div>
        <div style={{ display: 'flex' }}>
          {rækkefølge.map((id, i) => (
            <Kolonne key={`${id}-${kørsel}`} id={id} fælles={fælles} vis={visNavne} maal={visMaal} levering={levering} nu={nu}
              etiket={{ bogstav: BOGSTAVER[i]!, navn: VARIANTER.find((v) => v.id === id)!.navn }}
              vurdering={vurderinger[scenarie.navn]?.[id] ?? 0} vurder={(n) => vurder(id, n)} />
          ))}
        </div>
      </div>
    </SettingsProvider>
  )
}
createRoot(document.getElementById('root')!).render(<Lab />)
