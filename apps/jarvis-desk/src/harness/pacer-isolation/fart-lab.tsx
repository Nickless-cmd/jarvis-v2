/**
 * FART-LAB — én tekststrøm ad gangen i normal samtalebredde (820 px, som `chat-viewport.css`).
 * D (SP10+R2+G06) og E (Soft, original) som reference, plus H (fastholdt tempo): ét tempo fra første til sidste tegn.
 * Hver ved 100 / 80 / 65 % hastighed.
 *
 * Hastigheden skalerer KUN den rate der bliver til tegn (`fart` i candidates.mjs); rytme og glidning er uændrede.
 * «Regulering» vælger om backlog-reguleringen ser den fulde buffer (uændret) eller en buffer skaleret med farten
 * (afdæmpet), så den ikke trækker tempoet tilbage mod kilden. Se docs/audits/2026-12-01-pacer-fart.md.
 *
 * Samme tekst, leveringsplan, typografi og faktiske `MarkdownRenderer` som pacer-lab. Ingen kunstige pauser og
 * ingen ekstra catch-up: der er kun motorens egen adfærd. Ikke produktion.
 */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '../../styles/tokens.css'
import '../../styles/app.css'
import '../../styles/liveness.css'
import '../../styles/raekkevisning.css'
import '../../styles/chat-reading.css'
import { MarkdownRenderer } from '../../components/rich/MarkdownRenderer'
import { SettingsProvider } from '../../contexts/SettingsContext'
import { fadeMsForRate, delayMsForFade } from '../../lib/paceFade'
import { advance, startClock, KATALOG, holdCfg, type Clock } from './candidates.mjs'
import { LAB_SCENARIER, byggTekst } from './lab.mjs'

document.documentElement.dataset.theme = 'dark'

const VARIANTER = {
  D: { navn: 'D (SP10+R2+G06)', cfg: 'SP10+R2+G06', hold: false },
  E: { navn: 'E (Soft, original)', cfg: 'K', hold: false },
  H: { navn: 'H (fastholdt tempo)', cfg: 'hold', hold: true },
} as const
type V = keyof typeof VARIANTER
const FARTER = [1, 0.8, 0.65] as const
type Reg = 'uaendret' | 'afdaempet'
interface Vurdering { scenarie: string; variant: string; hastighed: number; regulering: string; naturlighed: number }
type Levering = { t: number; kum: number }

function useMotor(cfgNavn: string, fart: number, reg: Reg, hold: boolean, leveret: number, rateRef: { current: number }) {
  const [shown, setShown] = useState(0)
  const st = useRef({ clock: startClock() as Clock, shown: 0, aktiv: false, kum: 0, død: false, raf: 0 })
  st.current.kum = leveret
  useEffect(() => () => { st.current.død = true; cancelAnimationFrame(st.current.raf) }, [])
  useEffect(() => {
    const s = st.current
    if (s.aktiv || s.shown >= leveret) return
    s.aktiv = true
    s.clock.lastFrame = performance.now()
    // H bærer selv hastigheden (hold.f); D og E skaleres via `fart` på den rate der bliver til tegn.
    const cfg = hold ? holdCfg(fart) : { ...(KATALOG[cfgNavn] ?? {}), fart, fartRegulering: reg }
    const tik = (now: number) => {
      const cur = st.current
      if (cur.død) return
      const o = advance(cfg, cur.clock, now, cur.kum, cur.shown)
      cur.clock = o.clock; cur.shown += o.step
      rateRef.current = o.clock.rate * (hold ? 1 : fart) // ordfaden følger den FAKTISKE visningshastighed
      if (o.step > 0) setShown(cur.shown)
      if (cur.shown < cur.kum) cur.raf = requestAnimationFrame(tik); else cur.aktiv = false
    }
    s.raf = requestAnimationFrame(tik)
  }, [leveret, cfgNavn, fart, reg, hold, rateRef])
  return shown
}

function Strøm({ fuld, segmenter, leveret, alleLeveret, cfg, hold, fart, reg, maal, levering, nu }: {
  fuld: string; segmenter: ReturnType<typeof byggTekst>['segmenter']; leveret: number; alleLeveret: boolean
  cfg: string; hold: boolean; fart: number; reg: Reg; maal: boolean; levering: Levering[]; nu: number
}) {
  const rateRef = useRef(0)
  const vist = useMotor(cfg, fart, reg, hold, leveret, rateRef)
  const wrapRef = useRef<HTMLDivElement>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const klar = alleLeveret && vist >= leveret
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
  }, [])
  useLayoutEffect(() => {
    const el = scrollRef.current
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 140) el.scrollTop = el.scrollHeight
  }, [vist])
  const ventende = leveret - vist
  const ældste = ventende > 0 ? nu - (levering.find((l) => l.kum >= vist + 1)?.t ?? nu) : 0
  return (
    <div data-strom data-cfg={cfg} data-fart={fart} data-reg={reg} style={{ maxWidth: 820, width: '100%', margin: '0 auto' }}>
      {maal && <div data-maal style={{ color: '#9aa', font: '11px ui-monospace,monospace', padding: '4px 12px' }}>tempo {Math.round(rateRef.current)} tegn/s · venter {ventende} · ældste {Math.round(ældste)} ms</div>}
      <div ref={scrollRef} data-scroll style={{ height: 'calc(100vh - 170px)', overflowY: 'auto', padding: '8px 12px' }}>
        <div className="msg-jarvis-wrap" ref={wrapRef}>
          <div className="raekkevisning">
            {segmenter.map((s, i) => {
              if (vist <= s.fra) return null
              const t = fuld.slice(s.fra, Math.min(s.til, vist))
              const md = <MarkdownRenderer text={t} streaming={!klar} hale={!klar} bevarBlokke blokId={`fart-${i}`} />
              return s.art === 'svar' ? <div key={i} className="rv-svar"><div className="rv-svar-tekst">{md}</div></div> : <div key={i} className="rv-mellem">{md}</div>
            })}
          </div>
        </div>
      </div>
    </div>
  )
}

function Lab() {
  const [scenarieIx, setScenarieIx] = useState(7) // «Afsluttende besvarelse, jævn»: starter med det samme (de agentiske scenarier har op til 8 s serverlatens før første tegn)
  const scenarie = LAB_SCENARIER[scenarieIx]!
  const { tekst: fuld, segmenter } = useMemo(() => byggTekst(scenarie), [scenarie])
  const [variant, setVariant] = useState<V>('D')
  const [hastighed, setHastighed] = useState<number>(1)
  const [reg, setReg] = useState<Reg>('uaendret')
  const [blind, setBlind] = useState(false)
  const [afsloer, setAfsloer] = useState(false)
  const [maal, setMaal] = useState(false)
  const [kørsel, setKørsel] = useState(0)
  const [brugt, setBrugt] = useState<number>(1)
  const [leveret, setLeveret] = useState(0)
  const [alleLeveret, setAlleLeveret] = useState(false)
  const [levering, setLevering] = useState<Levering[]>([])
  const [nu, setNu] = useState(0)
  const [liste, setListe] = useState<Vurdering[]>([])
  const [score, setScore] = useState(0)
  const start = useRef(0)

  const afspil = useCallback(() => {
    // Blind hastighed: en tilfældig af de tre vælges og skjules, til man afslører den.
    const h = blind ? FARTER[Math.floor(Math.random() * 3)]! : hastighed
    // Leveringstilstanden nulstilles i SAMME batch, så strømmen ikke mounter med forrige kørsels fulde tegntal.
    setLeveret(0); setAlleLeveret(false); setLevering([]); setNu(0)
    setBrugt(h); setAfsloer(false); setScore(0); setKørsel((k) => k + 1)
  }, [blind, hastighed])
  useEffect(() => {
    if (kørsel === 0) return
    let kum = 0
    const l = scenarie.plan.map(([t, n]) => ({ t, kum: (kum += n) }))
    setLevering(l); setLeveret(0); setAlleLeveret(false); setNu(0)
    start.current = performance.now()
    const timere = l.map((x) => window.setTimeout(() => setLeveret(x.kum), x.t))
    timere.push(window.setTimeout(() => setAlleLeveret(true), (l.at(-1)?.t ?? 0) + 5))
    const ur = window.setInterval(() => setNu(performance.now() - start.current), 100)
    return () => { timere.forEach(clearTimeout); clearInterval(ur) }
  }, [kørsel, scenarie])
  useEffect(() => {
    const tast = (e: KeyboardEvent) => { if (e.code === 'Space' && !(e.target instanceof HTMLSelectElement)) { e.preventDefault(); afspil() } }
    window.addEventListener('keydown', tast)
    return () => window.removeEventListener('keydown', tast)
  }, [afspil])

  const gem = (n: number) => {
    setScore(n)
    setListe((l) => [...l.filter((x) => !(x.scenarie === scenarie.navn && x.variant === VARIANTER[variant].navn && x.hastighed === brugt && x.regulering === reg)),
      { scenarie: scenarie.navn, variant: VARIANTER[variant].navn, hastighed: Math.round(brugt * 100), regulering: VARIANTER[variant].hold ? 'n/a' : reg, naturlighed: n }])
  }
  const knap = { padding: '4px 12px' } as const
  const valg = (label: string, aktiv: boolean, klik: () => void, dis = false) => (
    <label key={label} style={{ marginRight: 8, opacity: dis ? 0.4 : 1 }}><input type="radio" disabled={dis} checked={aktiv} onChange={klik} /> {label}</label>
  )
  return (
    <SettingsProvider initialConfig={{ apiBaseUrl: '', authToken: null }}>
      <div style={{ font: '13px system-ui', color: '#e6e6e6', background: 'var(--bg, #15161a)', minHeight: '100vh' }}>
        <div style={{ maxWidth: 820, margin: '0 auto', padding: '8px 12px', borderBottom: '1px solid #2a2c33' }}>
          <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', marginBottom: 6 }}>
            <select aria-label="Scenarie" value={scenarieIx} onChange={(e) => { setScenarieIx(Number(e.target.value)); setKørsel(0) }} style={{ background: '#1d1f25', color: '#eee', padding: 4 }}>
              {LAB_SCENARIER.map((s, i) => <option key={s.navn} value={i}>{s.navn}</option>)}
            </select>
            <button onClick={afspil} style={knap}>{kørsel === 0 ? 'Afspil' : 'Gentag'}</button>
            <button onClick={() => setKørsel(0)} style={knap}>Stop</button>
            <span style={{ color: '#9aa' }}>{kørsel ? `${(nu / 1000).toFixed(1)} s · leveret ${leveret} tegn` : 'mellemrum starter'}</span>
          </div>
          <div data-valg style={{ display: 'flex', flexWrap: 'wrap', gap: 14 }}>
            <span>Variant: {(Object.keys(VARIANTER) as V[]).map((v) => valg(VARIANTER[v].navn, variant === v, () => setVariant(v)))}</span>
            <span>Hastighed: {FARTER.map((f) => valg(`${Math.round(f * 100)} %`, hastighed === f, () => setHastighed(f), blind))}</span>
            <span>Regulering: {valg('uændret', reg === 'uaendret', () => setReg('uaendret'), variant === 'H')}{valg('afdæmpet', reg === 'afdaempet', () => setReg('afdaempet'), variant === 'H')}</span>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14, marginTop: 6, alignItems: 'center' }}>
            <label><input type="checkbox" checked={blind} onChange={(e) => setBlind(e.target.checked)} /> Blind hastighed (tilfældig af de tre, skjult)</label>
            {blind && kørsel > 0 && <button onClick={() => setAfsloer(true)} style={knap}>Afslør hastighed</button>}
            {blind && afsloer && <b data-afsloeret style={{ color: '#e0b060' }}>{Math.round(brugt * 100)} %</b>}
            <label><input type="checkbox" checked={maal} onChange={(e) => setMaal(e.target.checked)} /> Vis målinger</label>
            <span>Naturlighed: <select aria-label="Naturlighed" value={score} onChange={(e) => gem(Number(e.target.value))} style={{ background: '#1d1f25', color: '#ddd' }}>
              <option value={0}>vurdér</option>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}</select></span>
            <button onClick={() => void navigator.clipboard?.writeText(JSON.stringify(liste, null, 2))} style={knap}>Kopiér vurderinger ({liste.length})</button>
          </div>
        </div>
        {kørsel > 0 && <Strøm key={`${kørsel}-${variant}-${brugt}-${reg}`} fuld={fuld} segmenter={segmenter} leveret={leveret} alleLeveret={alleLeveret}
          cfg={VARIANTER[variant].cfg} hold={VARIANTER[variant].hold} fart={brugt} reg={reg} maal={maal} levering={levering} nu={nu} />}
      </div>
    </SettingsProvider>
  )
}
createRoot(document.getElementById('root')!).render(<Lab />)
