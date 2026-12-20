import '../../styles/native-composition.css'
import { nativeBoxStyle } from './nativeBoxStyle'
import { FladeVaerktoejer } from './FladeVaerktoejer'
import { FladeTale, FladeTaleTekst, useErTaleVaert } from './fladeTale'
import { createContext, useContext, useEffect, useId, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import { RenderAckContext } from '../../lib/renderAckContext'
import { AlertTriangle, Book, CheckCircle2, CircleAlert, Clock, File, Flag, Folder, Heart, Info, Link, Mail, MapPin, Shield, Star, User, Zap } from 'lucide-react'
import { openExternalUrl } from '../../lib/host'
import { safeImageSrc } from '../../lib/sanitize'
import { interpolérUdtryk } from '../../lib/udtryk'
import { validerFelt } from '../../lib/formValidering'
import { parseNativeRichProgram, type NativeSpec } from './parseNativeRich'
export { parseNativeRichProgram, parseNativeRichSpec } from './parseNativeRich'
export type { NativeSpec } from './parseNativeRich'
import { fladeStatus, settleKontrol, vaelgVisning } from '../../lib/fladeVisning'
import { HtmlFlade } from './NativeHtmlFlade'
import { logFlade } from '../../lib/fladeLog'
import { WidgetPrompt } from './WidgetBlock'
import type { ApiConfig } from '../../lib/api'
import type { MessageVote, SurfaceVoteMap } from '../../lib/feedbackApi'
import { gemFladeRevision, hentFladeRevision } from '../../lib/fladeRevision'
import { DiffView } from './DiffView'
import { beskrivUdfald, normalisérUdfald, type FladeUdfald, nodeNoegle } from '../../lib/fladeHandling'
import { FladeDeferredTurnContext } from '../../lib/fladeDeferredTurn'
import type { DeferredToolUdfald } from '../../lib/fladeHandling'

const noAckSubscribe = () => () => {}
const noAckSnapshot = () => 0

/** Etiketten pr. leverance-tilstand. Bor her og ikke i render-grenen, så
 *  teksten og ikonet ikke kan drive fra hinanden. */
const LEVERANCE_ETIKET: Record<'leveret' | 'igang' | 'blokeret' | 'naeste', string> = {
  leveret: 'Leveret', igang: 'I gang', blokeret: 'Blokeret', naeste: 'Næste',
}


// Tekst kun for hjælpeteknologi: klippet til ét punkt, men stadig i tilgængelighedstræet.
const SKJULT_TIL_SKAERMLAESER = {
  position: 'absolute', width: 1, height: 1, margin: -1, padding: 0, overflow: 'hidden',
  clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap', border: 0,
} as const

function Heading({ title }: { title: string }) { return title ? <h4 className="native-rich-title">{title}</h4> : null }

/** Må `control` og `form` vises her? Chat og Code giver eksplicit tilladelse;
 *  andre visninger skal selv vælge det. Default er lukket. */
export const FladeKontrolContext = createContext(false)

/** G5 lag 2: API-config til flade-revisioner.
 *
 *  `NativeRichBlock` fik før kun `code` og `streaming` — den kunne ikke tale
 *  med serveren. Config kommer fra Chat- eller Code-visningen og føres
 *  herned gennem en kontekst frem for som prop: fladen kan
 *  sidde dybt i et træ, og hver mellemled skulle ellers bære den videre.
 *
 *  Default er `undefined`, og så gemmer fladen intet. Det er den sikre
 *  retning: en flade uden config (f.eks. tests eller harness) skal ikke
 *  skrive til en historik den ikke er en del af. */
export const FladeApiContext = createContext<ApiConfig | undefined>(undefined)

/**
 * Fladens præsentationsidentitet — hvor den lever, ikke hvad den indeholder.
 *
 * Type + bind-navne er STRUKTUR. To flader med identiske bind-navne er to
 * forskellige flader og må ikke dele historik (målt 8/12-2026: den gamle nøgle
 * gjorde præcis det). Identiteten kræver derfor samtalen, beskeden og fladens
 * plads blandt beskedens flader.
 *
 * `instans` er beskedens blok-identitet (`blokId`), som allerede er
 * host-genereret og stabil — ikke et render-indeks, der flytter sig når
 * grupperingen ændres.
 *
 * Default er `undefined`, og så gemmer fladen intet. Samme fail-closed regel
 * som `FladeApiContext`: hellere ingen historik end forkert historik.
 */
export interface FladePraesentation {
  sessionId: string
  beskedId: string
  instans: string
  /** Positionsbaseret stemme-identitet (række 83) når blokken ikke har et blokId. */
  stemmeInstans?: string
}
export const FladePraesentationContext = createContext<FladePraesentation | undefined>(undefined)

/**
 * Rollback-handtaget: `FladeNode` publicerer sin «anvend denne revision» til
 * værktøjslinjen, som er dens SØSKENDE og ikke kan nå dens state direkte.
 *
 * Ref'en ejes af blokken, så der findes præcis ét handtag pr. flade-instans.
 * Uden det ville en rollback kun skrive en ny revision på serveren mens den
 * flade brugeren ser stadig stod på de gamle tal — og en debounce der ventede
 * ville bagefter gemme de gamle tal oven på rollback-revisionen.
 */
export type FladeRollbackHandtag = (
  state: Record<string, number | string | boolean>,
  revision: number,
) => void
export const FladeRollbackContext = createContext<
  { current: FladeRollbackHandtag | null } | undefined
>(undefined)

/**
 * Flade-scopet stemmekanal (række 83): ejes af samtalevisningen (én GET pr.
 * session via `useFladeStemmer`), aldrig af den enkelte flade. Default er
 * `undefined` (fail-closed) så isolerede flade-tests uden session ikke får
 * ekstra knapper eller netværkskald ved mount.
 */
export interface FladeStemmerKanal {
  votes: SurfaceVoteMap
  stem: (
    messageId: string,
    surfaceId: string,
    vote: MessageVote,
    revision?: number,
    surfaceType?: string,
  ) => Promise<boolean>
}
export const FladeStemmerContext = createContext<FladeStemmerKanal | undefined>(undefined)

export function NativeRichBlock({
  code,
  hostMessageIsStreaming = false,
  fallbackNode = null,
  fladeInstans = '',
  fladeStemmeInstans = '',
  renderSource,
}: {
  code: string
  /** Beskeden fladen sidder i streamer stadig. Kilden regnes som streamende indtil JSON'en er komplet. */
  hostMessageIsStreaming?: boolean
  /** Vises kun når der hverken er en ny eller en sidst virkende flade. */
  fallbackNode?: ReactNode
  /** Beskedens blok-identitet — fladens plads blandt beskedens flader. */
  fladeInstans?: string
  /** Positionsbaseret fallback der kun må bære stemmen, ikke revisioner. */
  fladeStemmeInstans?: string
  renderSource?: { turn: string; blockIndex: number; start: number; end: number }
}) {
  // DIL lag 4. Et nyt program der fejler lader det SIDST VIRKENDE stå.
  const { spec: ny, program } = parseNativeRichProgram(code, hostMessageIsStreaming)
  const sidst = useRef<{ spec: NativeSpec; code: string } | null>(null)
  if (ny) sidst.current = { spec: ny, code }
  const visning = vaelgVisning(ny, sidst.current?.spec ?? null)
  // Kilden streamer så længe JSON'en ikke kan parses komplet (trunkeret eller helt ulæselig).
  const isSourceStreaming = hostMessageIsStreaming && (program === null || program.trunkeret)
  const [afvigelser, setAfvigelser] = useState<string[]>([])
  // Brugerens redigerede form. Nulstilles når kilden skifter, så en ny flade
  // ikke arver den forrige beskedens redigering.
  const [redigeret, setRedigeret] = useState<NativeSpec | null>(null)
  useEffect(() => { setRedigeret(null) }, [code])
  // Visningstilstande (arkitektur-gab 1, 19/12/2026): inline · pip · fuldskærm.
  // Klassen lægges på den SAMME wrapper, så fladens lokale state (control,
  // form, scene) overlever at den åbnes ud — en kopi i et overlay ville miste
  // slidernes værdier og tvinge brugeren til at starte forfra.
  const [visningstilstand, setVisningstilstand] = useState<'inline' | 'pip' | 'fuldskaerm'>('inline')
  useEffect(() => {
    if (visningstilstand === 'inline') return
    const paaTast = (e: KeyboardEvent) => { if (e.key === 'Escape') setVisningstilstand('inline') }
    document.addEventListener('keydown', paaTast)
    return () => document.removeEventListener('keydown', paaTast)
  }, [visningstilstand])
  // Hooken SKAL stå før alle betingede returns nedenfor — samme krav som de
  // øvrige. Den læser den ydre præsentationskontekst og beriger den med
  // blokkens egen identitet, så to identiske flader i samme besked ikke deler
  // historik.
  const ydrePraesentation = useContext(FladePraesentationContext)
  // Én delt tale-region pr. dokument (række 71): se fladeTale.tsx for de målte tal.
  const taleVaert = useErTaleVaert()
  const domRef = useRef<HTMLDivElement | null>(null)
  const ack = useContext(RenderAckContext)
  const ackVersion = useSyncExternalStore(ack?.subscribe ?? noAckSubscribe, ack?.snapshot ?? noAckSnapshot)
  useEffect(() => {
    if (!ack || !renderSource) return
    if (!ny) {
      // Only a complete JSON document is a definitive parser failure; an
      // incomplete paced source remains unknown until its offer can match.
      try { JSON.parse(code) } catch { return }
      ack.failed(renderSource.blockIndex, renderSource.start, renderSource.end, renderSource.turn)
      return
    }
    if (!program || program.trunkeret || visning.fallback || !domRef.current?.isConnected) return
    // The HTML renderer is deliberately unavailable until its network
    // boundary is enforced; mounting its placeholder is not a render success.
    if (ny.type === 'html') {
      ack.failed(renderSource.blockIndex, renderSource.start, renderSource.end, renderSource.turn)
      return
    }
    ack.mounted(renderSource.blockIndex, renderSource.start, renderSource.end, renderSource.turn)
  }, [ack, ackVersion, renderSource?.turn, renderSource?.blockIndex, renderSource?.start, renderSource?.end, code, ny, program, visning.fallback])
  // Ét handtag pr. flade-instans: FladeNode skriver sin «anvend revision»
  // her, og værktøjslinjen kalder det efter en accepteret rollback.
  const rollbackHandtag = useRef<FladeRollbackHandtag | null>(null)
  const afsluttet = !isSourceStreaming && !hostMessageIsStreaming

  // S3: efterkontrol af det TEGNEDE resultat når streamen er stoppet.
  useEffect(() => {
    if (!afsluttet || !ny || !program) { setAfvigelser([]); return }
    const r = settleKontrol(program, ny, domRef.current?.textContent ?? '')
    setAfvigelser(r.afvigelser)
    if (!r.ok) {
      logFlade({
        udfald: 'settle-afvigelse', foer: '', efter: '', blok: code,
        className: 'language-jarvis-ui', lang: 'jarvis-ui', kode: r.afvigelser.join(' | '),
      })
    }
  }, [afsluttet, code]) // eslint-disable-line react-hooks/exhaustive-deps

  const recoveryUnavailable = Boolean(ack && renderSource && ack.unavailableFor(renderSource.blockIndex, renderSource.start, renderSource.end, renderSource.turn))
  if (!visning.spec) return <>{fallbackNode}{recoveryUnavailable && <p role="status">Fladen kunne ikke gendannes. Prøv igen senere.</p>}</>
  const status = fladeStatus({
    isSourceStreaming,
    hostMessageIsStreaming,
    fallback: visning.fallback,
    afvigelser,
  })
  // `key` er bundet til INDHOLDET af den viste flade (29/10-2026), ikke til renderet. Ved en
  // fallback står nøglen stille, så den gamle flade ikke remountes og erstattes.
  const nøgle = sidst.current?.code ?? code
  return (
    <>
      <div className={`flade-ankomst${visningstilstand === 'fuldskaerm' ? ' flade-ankomst--fuldskaerm' : visningstilstand === 'pip' ? ' flade-ankomst--pip' : ''}`} key={nøgle} ref={domRef}
        data-flade-noder={JSON.stringify(toolNoegler(redigeret ?? visning.spec))}>
        <FladeRollbackContext.Provider value={rollbackHandtag}>
          <FladePraesentationContext.Provider
            value={
              ydrePraesentation
                ? {
                    ...ydrePraesentation,
                    instans: fladeInstans || ydrePraesentation.instans,
                    stemmeInstans: fladeStemmeInstans || fladeInstans || ydrePraesentation.instans,
                  }
                : undefined
            }
          >
            <FladeNode spec={redigeret ?? visning.spec} />
            {/* Værktøjslinjen står INDE i provideren: den skal se samme
                instans som fladen, ellers deler to flader i samme besked
                historik (målt 9/12-2026). Den får den VISTE form, så et gem
                skriver det brugeren står med — ikke det fladen startede med. */}
            {!isSourceStreaming ? (
              <FladeVaerktoejer spec={redigeret ?? visning.spec} onRediger={setRedigeret} />
            ) : null}
          </FladePraesentationContext.Provider>
        </FladeRollbackContext.Provider>
        {!isSourceStreaming ? (
          <div className="flade-visningstilstande" role="group" aria-label="Visningstilstand">
            <button type="button" className="flade-visning-knap"
              aria-pressed={visningstilstand === 'pip'}
              onClick={() => setVisningstilstand((v) => (v === 'pip' ? 'inline' : 'pip'))}>
              {visningstilstand === 'pip' ? 'Luk pip' : 'Pip'}
            </button>
            <button type="button" className="flade-visning-knap"
              aria-pressed={visningstilstand === 'fuldskaerm'}
              onClick={() => setVisningstilstand((v) => (v === 'fuldskaerm' ? 'inline' : 'fuldskaerm'))}>
              {visningstilstand === 'fuldskaerm' ? 'Luk fuldskærm' : 'Fuldskærm'}
            </button>
          </div>
        ) : null}
      </div>
      {status ? <div className="flade-status">{status}</div> : null}
      <FladeTaleTekst tekst={status ?? ''} />
      {taleVaert ? <FladeTale /> : null}
      {recoveryUnavailable && <p role="status">Fladen kunne ikke gendannes. Prøv igen senere.</p>}
    </>
  )
}

/** Nøglerne for fladens tool-noder, også i faner der ikke er fremme. */
function toolNoegler(spec: NativeSpec): string[] {
  if (spec.type === 'tool') return [nodeNoegle(spec.sti, spec.tool, spec.arguments)]
  if (spec.type === 'box') return spec.children.flatMap(toolNoegler)
  if (spec.type === 'tabs') return spec.tabs.flatMap((t) => t.children.flatMap(toolNoegler))
  return []
}

/** Antal identiske noder i beskedens TIDLIGERE flader. Uden besked-rod: ukendt. */
function nodeOrdinal(knap: Element, noegle: string): number | undefined {
  const rod = knap.closest('.chat-flow')
  const egen = knap.closest('[data-flade-noder]')
  if (!rod || !egen) return undefined
  let antal = 0
  for (const flade of rod.querySelectorAll('[data-flade-noder]')) {
    if (flade === egen) break
    antal += (JSON.parse(flade.getAttribute('data-flade-noder') ?? '[]') as string[]).filter((k) => k === noegle).length
  }
  return antal
}

// Fjerde bølge (19/12-2026): tjekliste · søgetabel · kalender · netværk · kort.
// Tjekliste og søgetabel holder LOKAL state, så de er egne komponenter — et hook
// må ikke stå efter en betinget return i FladeNode.
function TjeklisteFlade({ spec }: { spec: Extract<NativeSpec, { type: 'checklist' }> }) {
  const [krydset, setKrydset] = useState<boolean[]>(() => spec.items.map((x) => x.checked))
  return <section className="native-rich native-checklist" aria-label={spec.title || 'Tjekliste'}>
    <Heading title={spec.title} />
    <ul className="native-checklist-liste">{spec.items.map((x, i) => <li key={`${x.label}-${i}`}>
      <label>
        <input type="checkbox" checked={krydset[i] ?? false}
          onChange={() => setKrydset((v) => v.map((b, j) => (j === i ? !b : b)))} />
        <span>{x.label}</span>
      </label>
    </li>)}</ul>
  </section>
}

function SoegetabelFlade({ spec }: { spec: Extract<NativeSpec, { type: 'searchtable' }> }) {
  const [soeg, setSoeg] = useState('')
  const q = soeg.trim().toLowerCase()
  const raekker = q ? spec.rows.filter((r) => r.some((c) => c.toLowerCase().includes(q))) : spec.rows
  return <section className="native-rich native-searchtable" aria-label={spec.title || 'Tabel'}>
    <Heading title={spec.title} />
    <input type="search" className="native-searchtable-soeg" value={soeg} placeholder="Søg…"
      aria-label="Søg i tabel" onChange={(e) => setSoeg(e.target.value)} />
    {raekker.length === 0
      ? <p className="native-searchtable-tom">Ingen rækker matcher «{soeg}»</p>
      : <table className="native-searchtable-tabel">
          <thead><tr>{spec.columns.map((c, i) => <th key={i} scope="col">{c}</th>)}</tr></thead>
          <tbody>{raekker.map((r, ri) => <tr key={ri}>{r.map((c, ci) => <td key={ci}>{c}</td>)}</tr>)}</tbody>
        </table>}
  </section>
}

function KalenderFlade({ spec }: { spec: Extract<NativeSpec, { type: 'calendar' }> }) {
  const foerste = new Date(spec.year, spec.month - 1, 1)
  const dage = new Date(spec.year, spec.month, 0).getDate()
  const forskydning = (foerste.getDay() + 6) % 7
  const maerker = new Map(spec.marks.map((m) => [m.day, m.label]))
  const ugedage = ['man', 'tir', 'ons', 'tor', 'fre', 'lør', 'søn']
  return <section className="native-rich native-calendar" aria-label={spec.title || 'Kalender'}>
    <Heading title={spec.title} />
    <div className="native-calendar-gitter">
      {ugedage.map((u) => <span key={u} className="native-calendar-ugedag">{u}</span>)}
      {Array.from({ length: forskydning }, (_, i) => <span key={`t${i}`} aria-hidden="true" />)}
      {Array.from({ length: dage }, (_, i) => {
        const dag = i + 1
        const note = maerker.get(dag)
        return <span key={dag} className={`native-calendar-dag${note ? ' er-maerket' : ''}`}
          title={note ? `${dag}: ${note}` : undefined}>
          <span className="native-calendar-tal">{dag}</span>
          {note && <span className="native-calendar-note">{note}</span>}
        </span>
      })}
    </div>
  </section>
}

function NetvaerkFlade({ spec }: { spec: Extract<NativeSpec, { type: 'network' }> }) {
  const n = Math.max(1, spec.nodes.length)
  const pos = new Map(spec.nodes.map((node, i) => {
    const vinkel = (2 * Math.PI * i) / n - Math.PI / 2
    return [node.id, { x: 50 + 34 * Math.cos(vinkel), y: 50 + 34 * Math.sin(vinkel) }] as const
  }))
  return <section className="native-rich native-network" aria-label={spec.title || 'Netværk'}>
    <Heading title={spec.title} />
    <svg viewBox="0 0 100 100" className="native-network-svg" role="img"
      aria-label={`${spec.title || 'Netværk'}: ${spec.nodes.length} noder, ${spec.edges.length} kanter`}>
      {spec.edges.map((e, i) => {
        const a = pos.get(e.from), b = pos.get(e.to)
        if (!a || !b) return null
        return <line key={`e${i}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className="native-network-kant" />
      })}
      {spec.nodes.map((node) => {
        const p = pos.get(node.id)
        if (!p) return null
        return <g key={node.id}>
          <circle cx={p.x} cy={p.y} r={7} className="native-network-node" />
          <text x={p.x} y={p.y + 2} textAnchor="middle" className="native-network-label">{node.label}</text>
        </g>
      })}
    </svg>
  </section>
}

function KortFlade({ spec }: { spec: Extract<NativeSpec, { type: 'map' }> }) {
  return <section className="native-rich native-map" aria-label={spec.title || 'Kort'}>
    <Heading title={spec.title} />
    <ul className="native-map-punkter">{spec.points.map((p, i) => {
      const q = p.latitude !== undefined && p.longitude !== undefined ? `${p.latitude},${p.longitude}` : p.address
      return <li key={`${p.label}-${i}`}>
        <MapPin size={18} aria-hidden="true" />
        <div>
          <strong>{p.label}</strong>
          {p.address && <p>{p.address}</p>}
          <button type="button" onClick={() => openExternalUrl(`https://www.openstreetmap.org/search?query=${encodeURIComponent(q)}`)}>Åbn kort</button>
        </div>
      </li>
    })}</ul>
  </section>
}

function GnistlinjeFlade({ spec }: { spec: Extract<NativeSpec, { type: 'sparkline' }> }) {
  return <section className="native-rich native-sparkline" aria-label={spec.title || 'Gnistlinje'}>
    <Heading title={spec.title} />
    <ul className="native-sparkline-liste">{spec.items.map((x, i) => {
      const min = Math.min(...x.values)
      const max = Math.max(...x.values)
      const spaend = max - min || 1
      const punkter = x.values.map((v, j) => `${(j / (x.values.length - 1)) * 100},${22 - ((v - min) / spaend) * 20}`).join(' ')
      return <li key={`${x.label}-${i}`}>
        <span className="native-sparkline-label">{x.label}</span>
        <svg viewBox="0 0 100 24" className="native-sparkline-svg" role="img"
          aria-label={`${x.label}: ${x.values.join(', ')}`} preserveAspectRatio="none">
          <polyline points={punkter} className="native-sparkline-streg" />
        </svg>
        <output className="native-sparkline-tal">{x.values[x.values.length - 1]}</output>
        {x.detail && <small>{x.detail}</small>}
      </li>
    })}</ul>
  </section>
}

function RetningFlade({ spec }: { spec: Extract<NativeSpec, { type: 'statdelta' }> }) {
  const pil = { up: '↑', down: '↓', flat: '→' } as const
  return <section className="native-rich native-statdelta" aria-label={spec.title || 'Tal med retning'}>
    <Heading title={spec.title} />
    <div className="native-statdelta-raekke">{spec.items.map((x, i) => <div key={`${x.label}-${i}`} className="native-statdelta-post">
      <span className="native-statdelta-label">{x.label}</span>
      <strong className="native-statdelta-vaerdi">{x.value}</strong>
      {x.delta && <span className={`native-statdelta-delta er-${x.direction}`}>{pil[x.direction]} {x.delta}</span>}
      {x.detail && <small>{x.detail}</small>}
    </div>)}</div>
  </section>
}

function TomTilstandFlade({ spec }: { spec: Extract<NativeSpec, { type: 'emptystate' }> }) {
  return <section className="native-rich native-emptystate" aria-label={spec.title || 'Ingen data'} aria-busy={spec.loading || undefined}>
    <Heading title={spec.title} />
    {spec.loading && <div className="native-skeleton" aria-hidden="true"><span /><span /><span /></div>}
    {spec.body && <p className="native-emptystate-tekst">{spec.body}</p>}
  </section>
}

function KildeFlade({ spec }: { spec: Extract<NativeSpec, { type: 'citation' }> }) {
  return <section className="native-rich native-citation" aria-label={spec.title || 'Kilder'}>
    <Heading title={spec.title} />
    <ol className="native-citation-liste">{spec.items.map((x, i) => <li key={`${x.id}-${i}`}>
      <span className="native-citation-nr">[{x.id}]</span>
      {x.href
        ? <button type="button" className="native-citation-kilde" onClick={() => openExternalUrl(x.href)}>{x.source}</button>
        : <span className="native-citation-kilde">{x.source}</span>}
      {x.quote && <q className="native-citation-citat">{x.quote}</q>}
    </li>)}</ol>
  </section>
}

const IKONER: Record<string, typeof Info> = {
  check: CheckCircle2, alert: AlertTriangle, info: Info, star: Star, flag: Flag,
  clock: Clock, user: User, folder: Folder, file: File, link: Link, pin: MapPin,
  heart: Heart, bolt: Zap, shield: Shield, book: Book, mail: Mail,
}

function BilledeFlade({ spec }: { spec: Extract<NativeSpec, { type: 'image' }> }) {
  const sikker = safeImageSrc(spec.src)
  return <figure className="native-rich native-image" aria-label={spec.title || spec.alt || 'Billede'}>
    <Heading title={spec.title} />
    {sikker
      ? <img src={sikker} alt={spec.alt} loading="lazy" />
      : <p className="native-image-afvist">Billedkilden er ikke tilladt</p>}
    {spec.caption && <figcaption>{spec.caption}</figcaption>}
  </figure>
}

function LottieFlade({ spec }: { spec: Extract<NativeSpec, { type: 'lottie' }> }) {
  const ref = useRef<HTMLDivElement | null>(null)
  const [fejl, setFejl] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    let anim: import('lottie-web').AnimationItem | null = null
    let afbrudt = false
    // Dynamisk import: lottie-web rører canvas ved import, og jsdom (test)
    // har intet canvas. Den statiske import væltede 94 testfiler.
    void import('lottie-web').then(({ default: lottie }) => {
      if (afbrudt) return
      try {
        anim = lottie.loadAnimation({
          container: el,
          renderer: 'svg',
          loop: spec.loop,
          autoplay: true,
          path: spec.src,
        })
        anim.addEventListener('data_failed', () => setFejl(true))
      } catch {
        setFejl(true)
      }
    }).catch(() => setFejl(true))
    return () => { afbrudt = true; anim?.destroy() }
  }, [spec.src, spec.loop])
  return <figure className="native-rich native-lottie" aria-label={spec.title || 'Animation'}>
    <Heading title={spec.title} />
    {fejl
      ? <p className="native-image-afvist">Animationen kunne ikke indlæses</p>
      : <div ref={ref} className="native-lottie-ramme" />}
  </figure>
}

function YoutubeFlade({ spec }: { spec: Extract<NativeSpec, { type: 'youtube' }> }) {
  // STRAM ALLOWLIST: id'et er allerede valideret til 11 tegn i parseren, og
  // origin'en er låst til youtube-nocookie.com. Ingen fri URL når herind.
  const src = `https://www.youtube-nocookie.com/embed/${spec.videoId}?rel=0`
  return <figure className="native-rich native-youtube" aria-label={spec.title || 'Video'}>
    <Heading title={spec.title} />
    <div className="native-youtube-ramme">
      <iframe
        src={src}
        title={spec.title || 'YouTube-video'}
        sandbox="allow-scripts allow-same-origin allow-presentation"
        referrerPolicy="no-referrer"
        allow="accelerometer; encrypted-media; gyroscope; picture-in-picture"
        allowFullScreen
        loading="lazy"
      />
    </div>
    {spec.caption && <figcaption>{spec.caption}</figcaption>}
  </figure>
}

function GalleriFlade({ spec }: { spec: Extract<NativeSpec, { type: 'carousel' }> }) {
  const [aktiv, setAktiv] = useState(0)
  const i = Math.min(aktiv, spec.items.length - 1)
  const x = spec.items[i] ?? spec.items[0]!
  const billede = x.src ? safeImageSrc(x.src) : null
  return <section className="native-rich native-carousel" aria-label={spec.title || 'Galleri'}>
    <Heading title={spec.title} />
    <div className="native-carousel-kort">
      {billede && <img src={billede} alt={x.label} loading="lazy" />}
      <strong>{x.label}</strong>
      {x.detail && <p>{x.detail}</p>}
    </div>
    <div className="native-carousel-styring">
      <button type="button" aria-label="Forrige" onClick={() => setAktiv((n) => (n - 1 + spec.items.length) % spec.items.length)}>‹</button>
      <span aria-live="polite">{i + 1} / {spec.items.length}</span>
      <button type="button" aria-label="Næste" onClick={() => setAktiv((n) => (n + 1) % spec.items.length)}>›</button>
    </div>
  </section>
}

function IkonFlade({ spec }: { spec: Extract<NativeSpec, { type: 'icon' }> }) {
  const Ikon = IKONER[spec.name] ?? Info
  return <section className="native-rich native-icon" aria-label={spec.title || spec.label || spec.name}>
    <Heading title={spec.title} />
    <p className="native-icon-rack"><Ikon size={20} aria-hidden="true" />{spec.label && <span>{spec.label}</span>}</p>
  </section>
}

function MaerkatFlade({ spec }: { spec: Extract<NativeSpec, { type: 'badge' }> }) {
  return <section className="native-rich native-badge" aria-label={spec.title || 'Mærkater'}>
    <Heading title={spec.title} />
    <p className="native-badge-rack">{spec.items.map((x, i) => <span key={`${x.label}-${i}`} className={`native-badge-pill native-badge-pill--${x.tone}`}>{x.label}</span>)}</p>
  </section>
}

function ListeFlade({ spec }: { spec: Extract<NativeSpec, { type: 'list' }> }) {
  const Liste = spec.ordered ? 'ol' : 'ul'
  return <section className="native-rich native-list" aria-label={spec.title || 'Liste'}>
    <Heading title={spec.title} />
    <Liste className="native-list-punkter">{spec.items.map((x, i) => <li key={`${x.label}-${i}`}>
      <strong>{x.label}</strong>{x.detail && <p>{x.detail}</p>}
    </li>)}</Liste>
  </section>
}

function VendekortFlade({ spec }: { spec: Extract<NativeSpec, { type: 'flashcard' }> }) {
  const [vendt, setVendt] = useState(false)
  return <section className="native-rich native-flashcard" aria-label={spec.title || 'Vendekort'}>
    <Heading title={spec.title} />
    <button type="button" className="native-flashcard-kort" onClick={() => setVendt((v) => !v)} aria-pressed={vendt}>
      <span className="native-flashcard-side">{vendt ? spec.back : spec.front}</span>
      <span className="native-flashcard-hjaelp">{vendt ? 'Klik for forsiden' : 'Klik for bagsiden'}</span>
    </button>
  </section>
}

function TipFlade({ spec }: { spec: Extract<NativeSpec, { type: 'tooltip' }> }) {
  const id = useId()
  return <section className="native-rich native-tooltip" aria-label={spec.title || 'Tip'}>
    <Heading title={spec.title} />
    <p className="native-tooltip-rack">
      <span className="native-tooltip-etiket" tabIndex={0} aria-describedby={id}>{spec.label}</span>
      <span id={id} className="native-tooltip-tekst" role="tooltip">{spec.text}</span>
    </p>
  </section>
}

function PopoverFlade({ spec }: { spec: Extract<NativeSpec, { type: 'popover' }> }) {
  const [aaben, setAaben] = useState(false)
  return <section className="native-rich native-popover" aria-label={spec.title || 'Popover'}>
    <Heading title={spec.title} />
    <button type="button" className="native-popover-knap" aria-expanded={aaben} onClick={() => setAaben((v) => !v)}>{spec.label}</button>
    {aaben && <div className="native-popover-panel" role="region" aria-label={spec.label}><p>{spec.body}</p></div>}
  </section>
}

function DagsordenFlade({ spec }: { spec: Extract<NativeSpec, { type: 'agenda' }> }) {
  return <section className="native-rich native-agenda" aria-label={spec.title || 'Dagsorden'}>
    <Heading title={spec.title} />
    <ol className="native-agenda-liste">{spec.items.map((x, i) => <li key={`${x.time}-${i}`}>
      <time className="native-agenda-tid">{x.time}</time>
      <div><strong>{x.title}</strong>{x.detail && <p>{x.detail}</p>}</div>
    </li>)}</ol>
  </section>
}

function KortvisningFlade({ spec }: { spec: Extract<NativeSpec, { type: 'mapview' }> }) {
  const minLat = Math.min(...spec.points.map((p) => p.latitude))
  const maxLat = Math.max(...spec.points.map((p) => p.latitude))
  const minLon = Math.min(...spec.points.map((p) => p.longitude))
  const maxLon = Math.max(...spec.points.map((p) => p.longitude))
  // Ét punkt har intet spænd: klemt op på 1 så delingen aldrig bliver NaN.
  const spaendLat = maxLat - minLat || 1
  const spaendLon = maxLon - minLon || 1
  const pos = (p: { latitude: number; longitude: number }) => ({
    x: 8 + ((p.longitude - minLon) / spaendLon) * 84,
    y: 92 - ((p.latitude - minLat) / spaendLat) * 84,
  })
  const vedNavn = new Map(spec.points.map((p) => [p.label, pos(p)]))
  const rute = spec.route.map((n) => vedNavn.get(n)).filter((p): p is { x: number; y: number } => Boolean(p))
  return <section className="native-rich native-mapview" aria-label={spec.title || 'Kortvisning'}>
    <Heading title={spec.title} />
    <svg viewBox="0 0 100 100" className="native-mapview-svg" role="img" aria-label={spec.points.map((p) => p.label).join(', ')}>
      {rute.length > 1 && <polyline points={rute.map((p) => `${p.x},${p.y}`).join(' ')} className="native-mapview-rute" />}
      {spec.points.map((p, i) => {
        const { x, y } = pos(p)
        return <g key={`${p.label}-${i}`}>
          <circle cx={x} cy={y} r={3.2} className="native-mapview-pin" />
          <text x={x} y={y - 5} textAnchor="middle" className="native-mapview-label">{p.label}</text>
        </g>
      })}
    </svg>
    <ul className="native-mapview-liste">{spec.points.map((p, i) => <li key={`${p.label}-${i}`}>
      <MapPin size={16} aria-hidden="true" />
      <div><strong>{p.label}</strong>{p.address && <p>{p.address}</p>}</div>
    </li>)}</ul>
  </section>
}

// Én node i fladetræet. Hver node er sin EGEN komponent med sine egne hooks,
// så `control` i et barn har sin egen state, og hook-rækkefølgen i hver
// instans er konstant uanset fladetype.
function FladeNode({ spec }: { spec: NativeSpec }) {
  const send = useContext(WidgetPrompt)
  const kontrolTilladt = useContext(FladeKontrolContext)
  const deferred = useContext(FladeDeferredTurnContext)
  // G5 lag 2: fladens revisionshistorik. Hooken står før alle betingede
  // returns — samme krav som de øvrige state-hooks ovenfor.
  const apiConfig = useContext(FladeApiContext)
  // Præsentationsidentiteten læses som PRIMITIVE værdier, ikke som objekt:
  // kontekst-værdien er en ny reference ved hver render, og et objekt i en
  // effekt-afhængighed ville få hentningen til at køre i ring.
  const praesentation = useContext(FladePraesentationContext)
  const pSes = praesentation?.sessionId ?? ''
  const pBes = praesentation?.beskedId ?? ''
  const pIns = praesentation?.instans ?? ''
  const widgetInstanceId = useId()
  // Lokal state for `control` (14/11-2026). Hooken SKAL stå før alle
  // betingede returns nedenfor: ellers ville hook-rækkefølgen skifte med
  // fladetypen, og React kaster ved næste render. Det er den fælde der gør
  // at en flade kan se rigtig ud én gang og dræbe visningen bagefter.
  const [kontrolVaerdier, setKontrolVaerdi] = useState<Record<string, number | string | boolean>>({})
  // G5 lag 2: er fladens gemte revision hentet? Uden flaget ville et gem
  // kunne sende brugerens første træk afsted FØR den gemte værdi er læst, og
  // dermed overskrive historikken med fladens medfødte tal.
  const [revisionHentet, setRevisionHentet] = useState(false)
  const [gemtRevision, setGemtRevision] = useState<number | null>(null)
  // Grundlaget for det næste gem: den revision brugeren redigerede oven på.
  // En ref og ikke state — gemmet ligger i en 600 ms-debounce, og en closure
  // ville sende det grundlag der gjaldt da håndtaget blev grebet, ikke det der
  // gælder når POST'en faktisk går.
  const gemtRevisionRef = useRef<number | null>(null)
  // Sat når serveren afviser et gem fordi grundlaget er forældet. Fladen
  // beholder sin lokale state, men brugeren skal kunne SE at den ikke blev
  // gemt — ellers ser et tabt gem ud som et gemt gem.
  const [revisionsKonflikt, setRevisionsKonflikt] = useState(false)
  const [revisionUtilgaengelig, setRevisionUtilgaengelig] = useState(false)
  // `gemtRevision` vises som et lille mærke: en flade der gemmer sig selv skal
  // kunne ses at have gjort det, ellers er historikken usynlig for brugeren.
  // Gemmet er debounced: en slider der trækkes hen over 40 trin ville ellers
  // give 40 POSTs og 40 revisioner af samme flade. 600 ms er længe nok til at
  // brugeren har sluppet håndtaget, og kort nok til at det føles gemt.
  const gemTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const gemSeneste = useRef<Record<string, number | string | boolean>>({})
  // Fladens bind-navne — grundlaget for både hentning og gem. `null` betyder
  // «denne fladetype har ingen lokal state», og så rører vi hverken netværk
  // eller historik.
  const revisionsBinds = (() => {
    if (spec.type === 'control' || spec.type === 'form' || spec.type === 'scene') {
      const navne = spec.fields.filter((f) => 'bind' in f && f.bind).map((f) => String((f as { bind: string }).bind))
      return navne.length ? navne.sort().join(',') : null
    }
    return null
  })()
  // Hent den gemte revision ÉN gang pr. flade. Uden `revisionHentet` ville
  // effekten køre igen ved hvert træk og overskrive brugerens state med den
  // gemte værdi midt i en interaktion.
  useEffect(() => {
    if (!apiConfig || !revisionsBinds || revisionHentet) return
    let afbrudt = false
    void (async () => {
      const fundet = await hentFladeRevision(apiConfig, spec.type, revisionsBinds, {
        identitet: { sessionId: pSes, beskedId: pBes, instans: pIns },
        onUtilgaengelig: () => { if (!afbrudt) setRevisionUtilgaengelig(true) },
      })
      if (afbrudt) return
      if (fundet) {
        // Kun felter fladen faktisk har: en gammel revision kan mangle et
        // bind der er kommet til siden, og et ukendt bind ville gøre
        // `kontrolVaerdier` til en blanding af to flade-versioner.
        const kendte = new Set(revisionsBinds.split(','))
        const brugbar: Record<string, number | string | boolean> = {}
        for (const [k, v] of Object.entries(fundet.state)) {
          if (kendte.has(k) && (typeof v === 'number' || typeof v === 'string' || typeof v === 'boolean')) {
            brugbar[k] = v
          }
        }
        if (Object.keys(brugbar).length) setKontrolVaerdi((forrige) => ({ ...brugbar, ...forrige }))
        gemtRevisionRef.current = fundet.revision
        setGemtRevision(fundet.revision)
      }
      setRevisionHentet(true)
    })()
    return () => { afbrudt = true }
  }, [apiConfig, revisionsBinds, revisionHentet, spec.type, pSes, pBes, pIns])
  // Gem brugerens ændring. Kaldes fra håndtagets onChange, så fladen gemmer
  // sig selv uden et modelkald — det er hele pointen i G5.
  const gemState = (naeste: Record<string, number | string | boolean>) => {
    if (!apiConfig || !revisionsBinds) return
    if (!revisionHentet) {
      setRevisionUtilgaengelig(true)
      return
    }
    if (revisionUtilgaengelig) return
    // GPT's review 8/12-2026: POST sendte kun de ÆNDREDE nøgler mens GET læste
    // alle. En revision der kun bærer den flyttede slider er en halv flade ved
    // hentning. Vi sender derfor et fuldt øjebliksbillede af alle bind.
    const fuld: Record<string, number | string | boolean> = {}
    for (const navn of revisionsBinds.split(',')) {
      const v = naeste[navn] !== undefined ? naeste[navn] : kontrolVaerdier[navn]
      if (typeof v === 'number' || typeof v === 'string' || typeof v === 'boolean') fuld[navn] = v
    }
    gemSeneste.current = Object.keys(fuld).length ? fuld : naeste
    if (gemTimer.current) clearTimeout(gemTimer.current)
    gemTimer.current = setTimeout(() => {
      void (async () => {
        const gemt = await gemFladeRevision(apiConfig, spec.type, gemSeneste.current, {
          identitet: { sessionId: pSes, beskedId: pBes, instans: pIns },
          // Uden grundlaget kan serveren ikke afvise et gem fra en forældet
          // fane, og den nyeste revision ville blive overskrevet i tavshed.
          expectedBaseRevision: gemtRevisionRef.current,
          onKonflikt: () => setRevisionsKonflikt(true),
          onUtilgaengelig: () => setRevisionUtilgaengelig(true),
        })
        if (gemt) {
          setRevisionUtilgaengelig(false)
          setRevisionsKonflikt(false)
          gemtRevisionRef.current = gemt.revision
          setGemtRevision(gemt.revision)
        }
      })()
    }, 600)
  }
  // Ryd timeren ved unmount: ellers kan et gem fyre efter fladen er væk, og
  // en sen tilbagevenden ville skrive en revision ingen har set.
  useEffect(() => () => {
    if (gemTimer.current) clearTimeout(gemTimer.current)
  }, [])
  // Rollback-handtaget. En rollback sker i værktøjslinjen, men state og
  // debounce bor her. Uden denne registrering ville fladen blive staaende paa
  // de gamle tal mens historikken fik en ny revision — og den ventende
  // debounce ville gemme de gamle tal oven paa rollback-revisionen.
  const rollbackRef = useContext(FladeRollbackContext)
  useEffect(() => {
    if (!rollbackRef) return
    rollbackRef.current = (state, revision) => {
      if (gemTimer.current) { clearTimeout(gemTimer.current); gemTimer.current = null }
      gemSeneste.current = {}
      gemtRevisionRef.current = revision
      setGemtRevision(revision)
      setRevisionsKonflikt(false)
      setKontrolVaerdi((forrige) => ({ ...forrige, ...state }))
    }
    return () => { rollbackRef.current = null }
  }, [rollbackRef])
  // Sortering for `table` (14/11-2026). Også en hook, og af samme grund som
  // ovenfor: den står før alle betingede returns, så rækkefølgen er konstant.
  // Sorteringen er LOKAL — den rører ikke data og sender intet afsted.
  const [sortering, setSortering] = useState<{ kolonne: number; retning: 1 | -1 } | null>(null)
  // Fanevalg for `tabs` (14/11-2026). Samme krav som ovenfor: hooken står før
  // alle betingede returns, så rækkefølgen er konstant uanset fladetype.
  const [valgtFane, setValgtFane] = useState(0)
  // Udfaldet af den seneste handling fladen selv satte i gang (14/11-2026).
  // Også en hook, og af samme grund: den står før alle betingede returns.
  // `null` = ingen handling forsøgt endnu, hvilket er forskelligt fra
  // «forsøgt og gik galt» — fladen skal ikke bebrejde nogen noget den ikke har
  // prøvet.
  const [handlingUdfald, setHandlingUdfald] = useState<FladeUdfald | null>(null)
  const [toolUdfald, setToolUdfald] = useState<DeferredToolUdfald | null>(null)
  const [toolResultat, setToolResultat] = useState<unknown>(null)
  const [toolRevision, setToolRevision] = useState(0)
  const [toolKoerer, setToolKoerer] = useState(false)
  if (spec.type === 'box') return <section className={`native-rich native-box${spec.layout ? ' native-box--layout' : ''}`} aria-label={spec.title || 'Samling'}>
    <Heading title={spec.title} />
    <div data-columns={spec.layout?.columns} style={nativeBoxStyle(spec.layout)} className={`native-box-boern${spec.retning === 'kolonne' ? '' : ` native-box-boern--${spec.retning}`}`}>{spec.children.map((c, i) => <FladeNode key={`${c.type}-${i}`} spec={c} />)}</div>
  </section>
  if (spec.type === 'callout') {
    const Icon = spec.tone === 'success' ? CheckCircle2 : spec.tone === 'warning' ? AlertTriangle : spec.tone === 'danger' ? CircleAlert : Info
    return <aside className={`native-rich native-card native-callout tone-${spec.tone}`} aria-label={spec.title || 'Bemærkning'}>
      <Icon size={20} aria-hidden="true" /><div><Heading title={spec.title} />{spec.body && <p>{spec.body}</p>}</div>
    </aside>
  }
  if (spec.type === 'stats') return <section className="native-rich" aria-label={spec.title || 'Nøgletal'}>
    <Heading title={spec.title} /><dl className="native-stats">{spec.items.map((x, i) => <div key={`${x.label}-${i}`}><dt>{x.label}</dt><dd>{x.value}</dd>{x.detail && <small>{x.detail}</small>}</div>)}</dl>
  </section>
  if (spec.type === 'timeline') return <section className="native-rich" aria-label={spec.title || 'Tidslinje'}>
    <Heading title={spec.title} /><ol className="native-timeline">{spec.items.map((x, i) => <li className={`status-${x.status}`} key={`${x.title}-${i}`}><span className="native-timeline-dot" aria-hidden="true" /><div>{x.time && <time>{x.time}</time>}<strong>{x.title}</strong>{x.detail && <p>{x.detail}</p>}</div></li>)}</ol>
  </section>
  if (spec.type === 'comparison') return <section className="native-rich" aria-label={spec.title || 'Sammenligning'}>
    <Heading title={spec.title} /><div className="native-comparison-scroll"><table className="native-comparison"><thead><tr><th scope="col">Punkt</th>{spec.columns.map((x) => <th scope="col" key={x}>{x}</th>)}</tr></thead><tbody>{spec.rows.map((r, i) => <tr key={`${r.label}-${i}`}><th scope="row">{r.label}</th>{r.values.map((v, j) => <td key={j}>{v}</td>)}</tr>)}</tbody></table></div>
  </section>
  if (spec.type === 'choices') {
    // (14/11-2026) To tilstande, og forskellen er hele pointen:
    //
    // * CHAT MODE (`kontrolTilladt`): knappen er ALDRIG død. En flade der ser
    //   handlingsdygtig ud men har en tom indgangsbetingelse er den fejlform
    //   Bjørn kalder teater — så her forsøger den, og siger ærligt hvad der
    //   skete hvis det ikke gik. `delivered` viser intet: en tavs succes er
    //   korrekt, for turen fortsætter af sig selv i tråden.
    // * CODE MODE: uændret. Uden provider er knappen deaktiveret, som før.
    //   Maskinrummet skal ikke ændre adfærd fordi samtalen fik et udfald.
    const tryk = (prompt: string) => {
      // Uden modtager er knappen stadig trykbar i chat mode — så den må ikke
      // tie. Den gamle gren (`if (!send) return`) gjorde præcis det.
      let ud: FladeUdfald
      try {
        ud = normalisérUdfald(send?.(`[fra valgkort] ${prompt}`))
      } catch (e) {
        ud = { status: 'failed', kode: 'tool_failed', besked: String((e as Error)?.message || e), retryable: true }
      }
      setHandlingUdfald(ud.status === 'failed' ? ud : null)
    }
    const fejlTekst = handlingUdfald ? beskrivUdfald(handlingUdfald) : ''
    return <section className="native-rich native-card" aria-label={spec.title || 'Valgmuligheder'}>
      <Heading title={spec.title} />
      <div className="native-choices">{spec.options.map((x, i) => <button
        type="button"
        key={`${x.label}-${i}`}
        disabled={!kontrolTilladt && !send}
        onClick={() => tryk(x.prompt)}
      >{x.label}</button>)}</div>
      {fejlTekst && <p className="native-handling-fejl" role="note">{fejlTekst}</p>}
      <FladeTaleTekst tekst={fejlTekst} høflighed="assertive" />
    </section>
  }
  if (spec.type === 'tool') {
    if (!kontrolTilladt) return null
    const kør = async (knap: Element) => {
      if (!deferred || toolKoerer) return
      const ordinal = nodeOrdinal(knap, nodeNoegle(spec.sti, spec.tool, spec.arguments))
      setToolKoerer(true)
      const udfald = await deferred.run({
        address: {
          accountId: deferred.accountId,
          conversationId: deferred.conversationId,
          sourceMessageId: deferred.sourceMessageId,
          widgetInstanceId,
          contentRevision: toolRevision,
        },
        tool: spec.tool,
        arguments: spec.arguments,
        node: { sti: spec.sti, ordinal },
      })
      setToolUdfald(udfald)
      if (udfald.status === 'delivered') setToolResultat(udfald.result)
      // Også et afslag bærer serverens revision; ellers er næste tryk forældet.
      setToolRevision(udfald.address?.contentRevision ?? toolRevision)
      setToolKoerer(false)
    }
    const fejl = toolUdfald?.status === 'failed' ? beskrivUdfald(toolUdfald) : ''
    return <section className="native-rich native-card native-tool" aria-label={spec.title || spec.label}>
      <Heading title={spec.title} />
      <button type="button" disabled={toolKoerer || !deferred} onClick={(e) => void kør(e.currentTarget)}>
        {toolKoerer ? 'Arbejder…' : spec.label}
      </button>
      {toolResultat !== null && <p style={{ whiteSpace: 'pre-line' }} data-content-revision={toolRevision}>{typeof toolResultat === 'string' ? toolResultat : JSON.stringify(toolResultat, null, 2)}</p>}
      {fejl && <p className="native-handling-fejl" role="note">{fejl}</p>}
      <FladeTaleTekst tekst={fejl} høflighed="assertive" />
      {toolUdfald?.status === 'failed' && toolUdfald.retryable
        && <button type="button" onClick={(e) => void kør(e.currentTarget)}>Prøv igen</button>}
    </section>
  }
  if (spec.type === 'control') {
    // Visningen skal eksplicit give adgang; default er lukket.
    if (!kontrolTilladt) return null
    // Sliderens værdi: lokal state først, ellers den værdi fladen kom med.
    // Der er ingen `useEffect` der synkroniserer — state ER sandheden så snart
    // brugeren har rørt håndtaget, og ellers er den medfødte værdi.
    const aktuel = (bind: string, fallback: number): number => {
      // `kontrolVaerdier` bærer nu også tekst og bool (for `form`). Uden
      // typetjekket ville en `select`-værdi kunne lande i en slider.
      const v = kontrolVaerdier[bind]
      return typeof v === 'number' ? v : fallback
    }
    // `{bind}` og `{udtryk}` i et tekstfelt interpoleres fra felterne. Det er
    // her fladen svarer brugeren uden et modelkald: teksten regnes om ved
    // hvert træk. Siden 14/11-2026 gennem den lukkede evaluator, så
    // `{seats*29}` også virker — og så et ugyldigt udtryk degraderer til sin
    // egen tekst i stedet for at fjerne hele fladen.
    const interpolér = (s: string) => {
      const kontekst: Record<string, unknown> = { ...kontrolVaerdier }
      for (const f of spec.fields) if (f.kind === 'slider') kontekst[f.bind] = aktuel(f.bind, f.value)
      return interpolérUdtryk(s, kontekst).tekst
    }
    return <section className="native-rich native-control" aria-label={spec.title || 'Kontrol'}>
      <Heading title={spec.title} />
      <div className="native-control-felter">
        {spec.fields.map((f, i) => f.kind === 'slider' ? (
          <label className="native-control-slider" key={`${f.bind}-${i}`}>
            <span className="native-control-label">{f.label}</span>
            <input type="range" min={f.min} max={f.max} step={f.step}
              value={aktuel(f.bind, f.value)}
              onChange={(e) => {
                const n = Number(e.currentTarget.value)
                // Samme værn som i parseren: `Number('')` er 0, og en NaN ville
                // gøre håndtaget usynligt uden en fejl nogen steder.
                if (Number.isFinite(n)) {
                  setKontrolVaerdi((forrige) => {
                    const naeste = { ...forrige, [f.bind]: n }
                    gemState(naeste)
                    return naeste
                  })
                }
              }} />
            <output className="native-control-vaerdi">{aktuel(f.bind, f.value)}</output>
          </label>
        ) : <p key={`t-${i}`}>{interpolér(f.text)}</p>)}
      </div>
      {revisionUtilgaengelig && <p className="native-control-gemt" role="status">Revisionshistorik er midlertidigt utilgængelig. Ændringer gemmes ikke.</p>}
      {revisionsKonflikt && (
        <p className="native-control-gemt" role="status">
          Ikke gemt — fladen er ændret et andet sted. Dine værdier står stadig her.
        </p>
      )}
      {gemtRevision !== null && !revisionsKonflikt && !revisionUtilgaengelig && (
        <p className="native-control-gemt" aria-live="polite">Gemt</p>
      )}
    </section>
  }
  if (spec.type === 'html') {
    // (2/12-2026) Dokumentet er pakket af SERVEREN med CSP — vi pakker ikke
    // her. Sandkassen er den samme som widget-vejens: `allow-scripts` UDEN
    // `allow-same-origin`, så iframen har en uigennemsigtig origin og ikke
    // kan nå desks DOM, token eller storage. De to må aldrig stå sammen.
    //
    // Højden kommer fra dokumentet selv via `HOEJDE_SCRIPT` — samme script
    // som widget-vejen bruger, så der ikke findes to kopier der kan drive
    // fra hinanden.
    return <HtmlFlade spec={spec} />
  }
  if (spec.type === 'scene') {
    // (2/12-2026) FRI GEOMETRI — INGEN GATE. Historikken er værd at kende:
    // først sad gaten på hele grenen, og code mode fik en TOM beholder (og
    // efterkontrollen kaldte den «fladen blev tegnet uden synlig tekst»).
    // Så flyttede den ned på slideren, og fladen blev et STILLBILLEDE ved
    // feltets startværdi. Bjørn 2/12-2026: «vis slideren i code mode også —
    // du skal kunne tegne som du gjorde i chat mode». Gaten er derfor væk
    // helt: en scene er en visning med et håndtag, og den er den samme i
    // begge visninger. De to andre interaktive typer (`control`, `form`)
    // har stadig deres gate — den beslutning er ikke taget her.
    // Konteksten er ÉN state for alle fire projektioner — tekst, beregning,
    // farve og placering læser de samme nøgler. Det er pointen: der er ikke
    // et state-lag for formen og et andet for teksten.
    const kontekst: Record<string, unknown> = { ...kontrolVaerdier }
    for (const f of spec.fields) {
      const v = kontrolVaerdier[f.bind]
      kontekst[f.bind] = typeof v === 'number' ? v : f.value
    }
    // DYNAMISK POLITIK (2/12-2026) — én regel, ordret den samme i mobilen:
    //
    //   1. Et udtryk der REGNER, men lander uden for rammen, klemmes ind i
    //      den. Klemningen er IKKE tavs: elementet får `data-justeret`, så
    //      den kan ses i inspektionen og i testen. Uden klemningen ville en
    //      bredde på 200 tegne ud over rammen og skjule resten af fladen.
    //   2. Et udtryk der IKKE kan regnes (division med nul, tom streng,
    //      tekst) tegnes IKKE, og fladen viser én synlig linje om hvorfor.
    //      En form der stiltiende forsvinder er den fejl Bjørn kalder teater.
    //
    // Guarden har allerede afvist det den kunne BEVISE ved byggetid — den
    // sampler hele slidernes rum, ikke kun startværdien. Klemningen er
    // backstoppet for det den ikke kunne bevise.
    type Laest = { vaerdi: number; justeret: boolean; fejl: string }
    const laes = (s: string, lav: number, hoej: number, navn: string, standard: number): Laest => {
      if (!s) return { vaerdi: standard, justeret: false, fejl: '' }
      const r = interpolérUdtryk(s, kontekst)
      // Evaluatoren DEGRADERER selv — fx bliver `10 / (effekt - 100)` til 0 med
      // advarslen «"/" med nul — brugt som 0». Læste jeg kun `tekst`, ville
      // formen blive tegnet med en OPFUNDET værdi, og det er netop den tavse
      // fallback politikken forbyder. En advarsel er derfor en fejl her.
      if (r.advarsler.length) return { vaerdi: standard, justeret: false, fejl: `${navn}: ${r.advarsler[0]}` }
      const n = Number(String(r.tekst).replace(',', '.'))
      if (!Number.isFinite(n)) return { vaerdi: standard, justeret: false, fejl: navn }
      if (n < lav || n > hoej) return { vaerdi: Math.min(hoej, Math.max(lav, n)), justeret: true, fejl: '' }
      return { vaerdi: n, justeret: false, fejl: '' }
    }
    // Elementerne regnes FØR de tegnes, så et fejlet element kan udelades uden
    // at efterlade et hul i rækkefølgen. `i` er den oprindelige indeksværdi og
    // bruges som `key`, så en nabos DOM-node bevarer sin identitet når en
    // anden elements værdi ændrer sig.
    const tegnede: ReactNode[] = []
    const fejlede: string[] = []
    const justerede: string[] = []
    spec.elements.forEach((el, i) => {
      const x = laes(el.x, 0, 100, `x (element ${i + 1})`, 0)
      const y = laes(el.y, 0, 100, `y (element ${i + 1})`, 0)
      const w = laes(el.w, 0, 100, `w (element ${i + 1})`, 0)
      const h = laes(el.h, 0, 100, `h (element ${i + 1})`, 0)
      const r = laes(el.r, 0, 100, `r (element ${i + 1})`, 0)
      const hue = laes(el.hue, 0, 360, `hue (element ${i + 1})`, 210)
      const op = laes(el.opacity, 0, 1, `opacity (element ${i + 1})`, 1)
      const stroke = el.stroke ? laes(el.stroke, 0.1, 10, `stroke (element ${i + 1})`, 0.8) : null
      const rot = el.rotation ? laes(el.rotation, -360, 360, `rotation (element ${i + 1})`, 0) : null
      const skala = el.scale ? laes(el.scale, 0.1, 4, `scale (element ${i + 1})`, 1) : null
      const punkter = el.kind === 'polygon'
        ? el.points.map(([px, py], j) => [
            laes(px, 0, 100, `points[${j}].x (element ${i + 1})`, 0),
            laes(py, 0, 100, `points[${j}].y (element ${i + 1})`, 0),
          ])
        : []
      const fejl = [x, y, w, h, r, hue, op, stroke, rot, skala, ...punkter.flat()]
        .map((t) => t?.fejl).filter((f): f is string => Boolean(f))
      if (fejl.length) { fejlede.push(...fejl); return }
      const justeret = ([
        ['x', x], ['y', y], ['w', w], ['h', h], ['r', r], ['hue', hue], ['opacity', op],
        ['stroke', stroke], ['rotation', rot], ['scale', skala],
        ...punkter.flat().map((t, k) => [`points[${k >> 1}].${k % 2 ? 'y' : 'x'}`, t]),
      ] as Array<[string, Laest | null]>).filter(([, t]) => t?.justeret).map(([navn]) => navn).join(' ')
      if (justeret) justerede.push(`element ${i + 1}: ${justeret}`)
      const farve = `hsl(${Math.round(hue.vaerdi)}, 70%, 55%)`
      const opac = op.vaerdi
      // Streg/fyld: uden `stroke` og med fyld er et element tegnet præcis som
      // før. `fill: none` er en kontur og får altid en streg (default 0.8), så
      // den aldrig bliver usynlig.
      const fyldFarve = el.fill === 'none' ? 'none' : farve
      const kontur = el.stroke || el.fill === 'none'
        ? { stroke: farve, strokeWidth: stroke ? stroke.vaerdi : 0.8 }
        : {}
      // Rotation/skala om elementets centrum (rect/line: midten af boksen,
      // polygon: gennemsnit af punkterne, circle/text: (x, y)).
      let cx = x.vaerdi
      let cy = y.vaerdi
      if (el.kind === 'rect' || el.kind === 'line') { cx += w.vaerdi / 2; cy += h.vaerdi / 2 }
      if (el.kind === 'polygon') {
        cx = punkter.reduce((s, p) => s + p[0]!.vaerdi, 0) / punkter.length
        cy = punkter.reduce((s, p) => s + p[1]!.vaerdi, 0) / punkter.length
      }
      const transform = rot || skala
        ? `translate(${cx} ${cy}) rotate(${rot ? rot.vaerdi : 0}) scale(${skala ? skala.vaerdi : 1}) translate(${-cx} ${-cy})`
        : undefined
      if (el.kind === 'polygon') {
        tegnede.push(<polygon key={i} points={punkter.map((p) => `${p[0]!.vaerdi},${p[1]!.vaerdi}`).join(' ')}
          fill={fyldFarve} opacity={opac} data-justeret={justeret || undefined} {...kontur} transform={transform} />)
        return
      }
      if (el.kind === 'rect') {
        tegnede.push(<rect key={i} x={x.vaerdi} y={y.vaerdi} width={w.vaerdi} height={h.vaerdi}
          rx={1} fill={fyldFarve} opacity={opac} data-justeret={justeret || undefined} {...kontur} transform={transform} />)
        return
      }
      if (el.kind === 'circle') {
        tegnede.push(<circle key={i} cx={x.vaerdi} cy={y.vaerdi} r={r.vaerdi}
          fill={fyldFarve} opacity={opac} data-justeret={justeret || undefined} {...kontur} transform={transform} />)
        return
      }
      if (el.kind === 'line') {
        tegnede.push(<line key={i} x1={x.vaerdi} y1={y.vaerdi} x2={x.vaerdi + w.vaerdi}
          y2={y.vaerdi + h.vaerdi} stroke={farve} strokeWidth={stroke ? stroke.vaerdi : 0.8} strokeLinecap="round"
          opacity={opac} data-justeret={justeret || undefined} transform={transform} />)
        return
      }
      tegnede.push(<text key={i} x={x.vaerdi} y={y.vaerdi} fill={farve}
        fontSize={Math.max(2.5, Math.min(7, r.vaerdi || 4))} opacity={opac}
        data-justeret={justeret || undefined} transform={transform}>
        {interpolérUdtryk(el.label, kontekst).tekst}
      </text>)
    })
    return <section className="native-rich native-scene" aria-label={spec.title || 'Scene'}>
      <Heading title={spec.title} />
      {/* Kun håndtaget er interaktivt; geometrien er en visning og tegnes
          også i code mode. */}
      <div className="native-control-felter">
        {spec.fields.map((f, i) => {
          const v = kontrolVaerdier[f.bind]
          const aktuelVaerdi = typeof v === 'number' ? v : f.value
          return (
            <label className="native-control-slider" key={`${f.bind}-${i}`}>
              <span className="native-control-label">{f.label}</span>
              <input type="range" min={f.min} max={f.max} step={f.step}
                value={aktuelVaerdi}
                onChange={(e) => {
                  const n = Number(e.currentTarget.value)
                  if (Number.isFinite(n)) {
                    setKontrolVaerdi((forrige) => {
                      const naeste = { ...forrige, [f.bind]: n }
                      gemState(naeste)
                      return naeste
                    })
                  }
                }} />
              <output className="native-control-vaerdi">{aktuelVaerdi}</output>
            </label>
          )
        })}
      </div>
      <svg className="native-scene-flade" viewBox="0 0 100 100" role="img"
        aria-label={spec.title || 'Fri geometri'} preserveAspectRatio="xMidYMid meet">
        {tegnede}
      </svg>
      {fejlede.length > 0 && <p className="native-scene-fejl" role="note">
        {fejlede.length === 1
          ? `Et element kan ikke beregnes ved denne værdi: ${fejlede[0]}`
          : `${fejlede.length} elementer kan ikke beregnes ved denne værdi: ${fejlede.join(', ')}`}
      </p>}
      {justerede.length > 0 && <p className="native-scene-fejl" role="note">
        {`Klemt til rammen: ${justerede.join(' · ')}`}
      </p>}
    </section>
  }
  if (spec.type === 'keyvalue') return <section className="native-rich" aria-label={spec.title || 'Fakta'}>
    <Heading title={spec.title} /><dl className="native-keyvalue">{spec.items.map((x, i) => <div key={`${x.key}-${i}`}><dt>{x.key}</dt><dd>{x.value}{x.detail && <small>{x.detail}</small>}</dd></div>)}</dl>
  </section>
  if (spec.type === 'progress') return <section className="native-rich" aria-label={spec.title || 'Status'}>
    <Heading title={spec.title} /><div className="native-progress">{spec.items.map((x, i) => {
      // Klemt til 0–100: en værdi over `max` ville give en bjælke der løb ud
      // over rammen, og en negativ en bjælke der pegede baglæns.
      const pct = Math.max(0, Math.min(100, (x.value / x.max) * 100))
      return <div className="native-progress-post" key={`${x.label}-${i}`}>
        <div className="native-progress-hoved"><span>{x.label}</span><output>{x.value} / {x.max}</output></div>
        <div className="native-progress-bjaelke" role="progressbar" aria-label={x.label}
          aria-valuenow={x.value} aria-valuemin={0} aria-valuemax={x.max}>
          <span style={{ width: `${pct}%` }} />
        </div>
        {x.detail && <small>{x.detail}</small>}
      </div>
    })}</div>
  </section>
  if (spec.type === 'gauge') return <section className="native-rich native-gauge" aria-label={spec.title || 'Måler'}>
    <Heading title={spec.title} />
    <div className="native-gauge-raekke">{spec.items.map((x, i) => {
      const pct = Math.max(0, Math.min(100, (x.value / x.max) * 100))
      const r = 38, omkreds = 2 * Math.PI * r
      const straek = (pct / 100) * omkreds
      return <div className="native-gauge-post" key={`${x.label}-${i}`}>
        <svg viewBox="0 0 100 100" className="native-gauge-svg" role="img"
          aria-label={`${x.label}: ${x.value} af ${x.max} (${Math.round(pct)} %)`}>
          <circle cx="50" cy="50" r={r} className="native-gauge-bane" />
          <circle cx="50" cy="50" r={r} className="native-gauge-bue"
            strokeDasharray={`${straek} ${omkreds - straek}`} transform="rotate(-90 50 50)" />
          <text x="50" y="55" textAnchor="middle" className="native-gauge-tal">{Math.round(pct)}%</text>
        </svg>
        <div className="native-gauge-hoved"><span>{x.label}</span><output>{x.value} / {x.max}</output></div>
        {x.detail && <small>{x.detail}</small>}
      </div>
    })}</div>
  </section>
  if (spec.type === 'heatmap') {
    const alle = spec.rows.flatMap((r) => r.values).filter((v): v is number => v !== null)
    const min = alle.length ? Math.min(...alle) : 0
    const maks = alle.length ? Math.max(...alle) : 0
    const spaend = maks - min || 1
    const kolonner = Math.max(1, ...spec.rows.map((r) => r.values.length), spec.xLabels.length)
    return <section className="native-rich native-heatmap" aria-label={spec.title || 'Varmekort'}>
      <Heading title={spec.title} />
      <div className="native-heatmap-gitter" style={{ gridTemplateColumns: `minmax(52px, auto) repeat(${kolonner}, minmax(10px, 1fr))` }}>
        {spec.xLabels.length > 0 && <>
          <span />
          {Array.from({ length: kolonner }, (_, i) => <span key={`x${i}`} className="native-heatmap-akse">{spec.xLabels[i] ?? ''}</span>)}
        </>}
        {spec.rows.map((r, ri) => <div className="native-heatmap-raekke" key={`${r.label}-${ri}`} style={{ display: 'contents' }}>
          <span className="native-heatmap-navn">{r.label}</span>
          {Array.from({ length: kolonner }, (_, ci) => {
            const v = r.values[ci]
            if (v === null || v === undefined) return <span key={ci} className="native-heatmap-celle er-tom" />
            const andel = (v - min) / spaend
            return <span key={ci} className="native-heatmap-celle" style={{ opacity: 0.18 + 0.82 * andel }}
              title={`${r.label} ${spec.xLabels[ci] ?? ci}: ${v}`} />
          })}
        </div>)}
      </div>
    </section>
  }
  if (spec.type === 'board') return <section className="native-rich native-board" aria-label={spec.title || 'Tavle'}>
    <Heading title={spec.title} />
    <div className="native-board-kolonner">{spec.columns.map((k, i) => <div className="native-board-kolonne" key={`${k.label}-${i}`}>
      <div className="native-board-hoved"><span>{k.label}</span><output>{k.items.length}</output></div>
      {k.items.length === 0
        ? <p className="native-board-tom">ingen</p>
        : <ul className="native-board-poster">{k.items.map((p, j) => <li key={`${p.title}-${j}`} className="native-board-post">
            <span>{p.title}</span>{p.detail && <small>{p.detail}</small>}
          </li>)}</ul>}
    </div>)}</div>
  </section>
  if (spec.type === 'checklist') return <TjeklisteFlade spec={spec} />
  if (spec.type === 'searchtable') return <SoegetabelFlade spec={spec} />
  if (spec.type === 'calendar') return <KalenderFlade spec={spec} />
  if (spec.type === 'network') return <NetvaerkFlade spec={spec} />
  if (spec.type === 'map') return <KortFlade spec={spec} />
  if (spec.type === 'sparkline') return <GnistlinjeFlade spec={spec} />
  if (spec.type === 'statdelta') return <RetningFlade spec={spec} />
  if (spec.type === 'emptystate') return <TomTilstandFlade spec={spec} />
  if (spec.type === 'citation') return <KildeFlade spec={spec} />
  if (spec.type === 'agenda') return <DagsordenFlade spec={spec} />
  if (spec.type === 'mapview') return <KortvisningFlade spec={spec} />
  if (spec.type === 'image') return <BilledeFlade spec={spec} />
  if (spec.type === 'lottie') return <LottieFlade spec={spec} />
  if (spec.type === 'youtube') return <YoutubeFlade spec={spec} />
  if (spec.type === 'carousel') return <GalleriFlade spec={spec} />
  if (spec.type === 'icon') return <IkonFlade spec={spec} />
  if (spec.type === 'badge') return <MaerkatFlade spec={spec} />
  if (spec.type === 'list') return <ListeFlade spec={spec} />
  if (spec.type === 'flashcard') return <VendekortFlade spec={spec} />
  if (spec.type === 'tooltip') return <TipFlade spec={spec} />
  if (spec.type === 'popover') return <PopoverFlade spec={spec} />
  if (spec.type === 'followup') {
    const tryk = (prompt: string) => {
      let ud: FladeUdfald
      try {
        ud = normalisérUdfald(send?.(`[fra opfølgning] ${prompt}`))
      } catch (e) {
        ud = { status: 'failed', kode: 'tool_failed', besked: String((e as Error)?.message || e), retryable: true }
      }
      setHandlingUdfald(ud.status === 'failed' ? ud : null)
    }
    const fejlTekst = handlingUdfald ? beskrivUdfald(handlingUdfald) : ''
    return <section className="native-rich native-followup" aria-label={spec.title || 'Næste skridt'}>
      <Heading title={spec.title} />
      <div className="native-followup-pills">{spec.items.map((x, i) => <button
        type="button"
        key={`${x.label}-${i}`}
        disabled={!kontrolTilladt && !send}
        onClick={() => tryk(x.prompt)}
      >{x.label}</button>)}</div>
      {fejlTekst && <p className="native-handling-fejl" role="note">{fejlTekst}</p>}
      <FladeTaleTekst tekst={fejlTekst} høflighed="assertive" />
    </section>
  }
  if (spec.type === 'quote') return <blockquote className="native-rich native-quote" aria-label={spec.title || 'Citat'}>
    <Heading title={spec.title} /><p>{spec.text}</p>
    {spec.source && (spec.href
      ? <cite><button type="button" onClick={() => openExternalUrl(spec.href)}>{spec.source}</button></cite>
      : <cite>{spec.source}</cite>)}
  </blockquote>
  if (spec.type === 'code') return <section className="native-rich native-code" aria-label={spec.title || 'Kode'}>
    {(spec.title || spec.path) && <div className="native-code-hoved">
      <Heading title={spec.title} />{spec.path && <code className="native-code-sti">{spec.path}</code>}
    </div>}
    <pre className="native-code-blok">{spec.code.split('\n').map((l, i) => <span className="native-code-linje" key={i}>
      <span className="native-code-nr" aria-hidden="true">{spec.start + i}</span>
      <span className="native-code-tekst">{l || ' '}</span>
    </span>)}</pre>
  </section>
  if (spec.type === 'tabs') {
    // `Math.min` fordi antallet af faner kan ændre sig mellem to flader i samme
    // samtale: uden klemningen ville et gemt indeks pege ud i tomrummet og
    // fladen ville rendere ingenting — uden fejl.
    const idx = Math.min(valgtFane, spec.tabs.length - 1)
    const aktiv = spec.tabs[idx]
    // Parser og guard kræver mindst to faner, så grenen er i praksis uopnåelig.
    // Den står her fordi `noUncheckedIndexedAccess` ellers gør opslaget
    // «muligvis undefined» — og et typetjek er billigere end en tom flade.
    if (!aktiv) return null
    return <section className="native-rich native-tabs" aria-label={spec.title || 'Faner'}>
      <Heading title={spec.title} />
      <div className="native-tabs-liste" role="tablist" aria-label={spec.title || 'Faner'}
        onKeyDown={(e) => {
          // ARIA tabs-mønstret (acceptscenarie 71): piletaster, Home og End
          // flytter valget og fokus; kun den valgte fane står i tab-rækkefølgen.
          const n = spec.tabs.length
          const naeste = e.key === 'ArrowRight' ? (idx + 1) % n
            : e.key === 'ArrowLeft' ? (idx - 1 + n) % n
            : e.key === 'Home' ? 0
            : e.key === 'End' ? n - 1
            : -1
          if (naeste < 0) return
          e.preventDefault()
          setValgtFane(naeste)
          const knapper = e.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]')
          knapper[naeste]?.focus()
        }}>
        {spec.tabs.map((t, i) => <button type="button" role="tab" key={`${t.label}-${i}`}
          id={`${widgetInstanceId}-fane-${i}`} aria-controls={`${widgetInstanceId}-panel`}
          aria-selected={i === idx} tabIndex={i === idx ? 0 : -1}
          className={i === idx ? 'native-tab aktiv' : 'native-tab'}
          onClick={() => setValgtFane(i)}>{t.label}</button>)}
      </div>
      <div className="native-tabs-indhold" role="tabpanel" id={`${widgetInstanceId}-panel`}
        aria-labelledby={`${widgetInstanceId}-fane-${idx}`}>
        {aktiv.children.map((c, i) => <FladeNode key={`${idx}-${c.type}-${i}`} spec={c} />)}
      </div>
    </section>
  }
  if (spec.type === 'table') {
    // Sorteringen er LOKAL (14/11-2026): et klik på en kolonne ændrer kun
    // rækkefølgen i denne visning. Det er hele forskellen til en GFM-tabel, og
    // det koster nul modelkald.
    const raekker = sortering
      ? [...spec.rows].sort((a, b) => {
        const x = a[sortering.kolonne] ?? ''
        const y = b[sortering.kolonne] ?? ''
        // Tal sorteres som tal, ikke som tekst: ellers ville «10» komme før «9».
        const nx = Number(x.replace(',', '.'))
        const ny = Number(y.replace(',', '.'))
        const beggeTal = x.trim() !== '' && y.trim() !== ''
          && Number.isFinite(nx) && Number.isFinite(ny)
        const cmp = beggeTal ? nx - ny : x.localeCompare(y, 'da')
        return cmp * sortering.retning
      })
      : spec.rows
    return <section className="native-rich native-table" aria-label={spec.title || 'Tabel'}>
      <Heading title={spec.title} />
      <div className="native-table-ramme">
        <table>
          <thead><tr>{spec.columns.map((k, i) => <th key={`${k}-${i}`} scope="col">
            <button type="button" className="native-table-sorter"
              onClick={() => setSortering((forrige) => forrige?.kolonne === i
                ? { kolonne: i, retning: forrige.retning === 1 ? -1 : 1 }
                : { kolonne: i, retning: 1 })}>
              {k}{sortering?.kolonne === i && <span aria-hidden="true">{sortering.retning === 1 ? ' ▲' : ' ▼'}</span>}
            </button>
          </th>)}</tr></thead>
          <tbody>{raekker.map((r, i) => <tr key={i}>
            {r.map((c, j) => <td key={j}>{c}</td>)}
          </tr>)}</tbody>
        </table>
      </div>
    </section>
  }
  if (spec.type === 'chart') {
    // Inline SVG, ingen værktøjskald. Aksen og etiketterne regnes fra SAMME
    // geometri som søjlerne (9/12-2026): før lå kategorierne i en separat
    // flex-række med `space-between`, så de aldrig kunne flugte med
    // søjlepositionerne. Nu tegnes de inde i SVG'en på kategoriens centrum.
    const alle = spec.series.flatMap((s) => s.values)
    const dataMin = Math.min(...alle)
    const dataMaks = Math.max(...alle)
    // Søjler skal måles fra nul, ellers lyver højden om forholdet. Linjer
    // må gerne bruge data-spændet, så små udsving stadig er synlige.
    const nul = spec.kind === 'bar' ? Math.min(0, dataMin) : dataMin
    const top = spec.kind === 'bar' ? Math.max(0, dataMaks) : dataMaks
    const spaend = top - nul || 1
    const B = 360, H = 176, L = 40, R = 10, T = 12, Bm = 24
    const plotW = B - L - R
    const plotH = H - T - Bm
    const antal = Math.max(...spec.series.map((s) => s.values.length))
    const kategoriB = plotW / Math.max(1, antal)
    const perSerie = kategoriB / spec.series.length
    const px = (i: number) => antal <= 1 ? L + plotW / 2 : L + (i / (antal - 1)) * plotW
    const py = (v: number) => T + plotH - ((v - nul) / spaend) * plotH
    const xCenter = (i: number) => L + (i + 0.5) * kategoriB
    const fmt = (v: number): string => {
      if (Math.abs(v) >= 1000) return `${Math.round(v / 100) / 10}k`
      if (Number.isInteger(v)) return String(v)
      return String(Math.round(v * 10) / 10)
    }
    // Fire hjælpelinjer inkl. bund — nok til at aflæse, ikke så mange at de
    // konkurrerer med data.
    const gitter = [0, 0.25, 0.5, 0.75, 1].map((f) => nul + f * spaend)
    return <section className="native-rich native-chart" aria-label={spec.title || 'Graf'}>
      <Heading title={spec.title} />
      <svg viewBox={`0 0 ${B} ${H}`} className="native-chart-svg" role="img"
        aria-label={`${spec.kind === 'bar' ? 'Søjler' : 'Linje'}: ${spec.series.map((s, si) => `${s.name || `Serie ${si + 1}`} ${s.values.slice(0, 12).map((v, i) => `${spec.labels[i] ? `${spec.labels[i]} ` : ''}${v}`).join(', ')}`).join('; ')}`}>
        {gitter.map((v, gi) => {
          const y = py(v)
          return <g key={`g${gi}`}>
            <line x1={L} y1={y} x2={B - R} y2={y} className="native-chart-gitter" />
            <text x={L - 6} y={y + 3.5} className="native-chart-akse-tekst" textAnchor="end">{fmt(v)}</text>
          </g>
        })}
        <line x1={L} y1={H - Bm} x2={B - R} y2={H - Bm} className="native-chart-akse" />
        {spec.series.map((s, si) => s.values.length < 2 ? null : spec.kind === 'bar'
          ? s.values.map((v, i) => <rect key={`${si}-${i}`} className={`native-chart-soejle native-chart-serie-${si}`}
              x={xCenter(i) - (perSerie * spec.series.length) / 2 + si * perSerie + perSerie * 0.1}
              y={py(Math.max(nul, v))} width={Math.max(1, perSerie * 0.8)}
              height={Math.max(0, Math.abs(py(v) - py(nul)))}>
              <title>{`${s.name || `Serie ${si + 1}`}: ${v}${spec.labels[i] ? ` (${spec.labels[i]})` : ''}`}</title>
            </rect>
          )
          : <g key={si}>
              <polyline className={`native-chart-linje native-chart-serie-${si}`} fill="none"
                points={s.values.map((v, i) => `${px(i)},${py(v)}`).join(' ')} />
              {s.values.map((v, i) => <circle key={i} cx={px(i)} cy={py(v)} r={2.4}
                className={`native-chart-punkt native-chart-serie-${si}`}>
                <title>{`${s.name || `Serie ${si + 1}`}: ${v}${spec.labels[i] ? ` (${spec.labels[i]})` : ''}`}</title>
              </circle>)}
            </g>
        )}
        {spec.labels.slice(0, 8).map((l, i) => antal <= 8 || i % Math.ceil(antal / 8) === 0
          ? <text key={`x${i}`} x={spec.kind === 'bar' ? xCenter(i) : px(i)} y={H - 7}
              className="native-chart-akse-tekst" textAnchor="middle">{l}</text>
          : null)}
      </svg>
      <div className="native-chart-forklaring">
        {spec.series.map((s, i) => <span key={`${s.name}-${i}`} className={`native-chart-noegle native-chart-serie-${i}`}>
          {s.name || `Serie ${i + 1}`}
        </span>)}
      </div>
    </section>
  }
  if (spec.type === 'form') {
    // Samme eksplicitte adgang som `control`.
    if (!kontrolTilladt) return null
    const talV = (bind: string, fallback: number): number => {
      const v = kontrolVaerdier[bind]
      return typeof v === 'number' ? v : fallback
    }
    const tekstV = (bind: string, fallback: string): string => {
      const v = kontrolVaerdier[bind]
      return typeof v === 'string' ? v : fallback
    }
    const boolV = (bind: string, fallback: boolean): boolean => {
      const v = kontrolVaerdier[bind]
      return typeof v === 'boolean' ? v : fallback
    }
    // Alle felt-typer i konteksten — ikke kun sliderne. `form` har tekst,
    // select og toggle, og et udtryk som `{enheder * pris}` må ikke se en
    // tekst-værdi som 0 fordi den ikke blev lagt ind.
    const interpolér = (s: string) => {
      const kontekst: Record<string, unknown> = { ...kontrolVaerdier }
      for (const f of spec.fields) {
        if (f.kind === 'text') continue
        if (f.kind === 'slider') kontekst[f.bind] = talV(f.bind, f.value)
        else if (f.kind === 'select' || f.kind === 'input') kontekst[f.bind] = tekstV(f.bind, f.value)
        else kontekst[f.bind] = boolV(f.bind, f.value)
      }
      return interpolérUdtryk(s, kontekst).tekst
    }
    return <section className="native-rich native-form" aria-label={spec.title || 'Formular'}>
      <Heading title={spec.title} />
      <div className="native-control-felter">
        {spec.fields.map((f, i) => {
          if (f.kind === 'text') return <p key={`t-${i}`}>{interpolér(f.text)}</p>
          if (f.kind === 'slider') return <label className="native-control-slider" key={`${f.bind}-${i}`}>
            <span className="native-control-label">{f.label}</span>
            <input type="range" min={f.min} max={f.max} step={f.step}
              value={talV(f.bind, f.value)}
              onChange={(e) => {
                const n = Number(e.currentTarget.value)
                if (Number.isFinite(n)) setKontrolVaerdi((forrige) => ({ ...forrige, [f.bind]: n }))
              }} />
            <output className="native-control-vaerdi">{talV(f.bind, f.value)}</output>
          </label>
          if (f.kind === 'select') return <label className="native-form-select" key={`${f.bind}-${i}`}>
            <span className="native-control-label">{f.label}</span>
            <select value={tekstV(f.bind, f.value)}
              onChange={(e) => {
                // `currentTarget` nulstilles når handleren returnerer. Læses den
                // inde i opdateringsfunktionen — som kører under render, bagefter —
                // er den `null`, og React kaster «Cannot read properties of null».
                const v = e.currentTarget.value
                setKontrolVaerdi((forrige) => {
                  const naeste = { ...forrige, [f.bind]: v }
                  gemState(naeste)
                  return naeste
                })
              }}>
              {f.options.map((o) => <option key={o} value={o}>{o}</option>)}
            </select>
          </label>
          if (f.kind === 'input') {
            const vaerdi = tekstV(f.bind, f.value)
            const fejl = validerFelt(vaerdi, f)
            return <label className="native-form-input" key={`${f.bind}-${i}`}>
              <span className="native-control-label">{f.label}</span>
              <input type="text" value={vaerdi} placeholder={f.placeholder || undefined}
                aria-invalid={fejl ? true : undefined}
                onChange={(e) => {
                  const v = e.currentTarget.value
                  setKontrolVaerdi((forrige) => {
                    const naeste = { ...forrige, [f.bind]: v }
                    gemState(naeste)
                    return naeste
                  })
                }} />
              {fejl ? <small className="native-form-fejl" role="status">{fejl}</small> : null}
            </label>
          }
          return <label className="native-form-toggle" key={`${f.bind}-${i}`}>
            <input type="checkbox" checked={boolV(f.bind, f.value)}
              onChange={(e) => {
                // Samme fælde som select: værdien skal ud af eventet FØR state-kaldet.
                const v = e.currentTarget.checked
                setKontrolVaerdi((forrige) => {
                  const naeste = { ...forrige, [f.bind]: v }
                  gemState(naeste)
                  return naeste
                })
              }} />
            <span>{f.label}</span>
          </label>
        })}
      </div>
      {revisionUtilgaengelig && <p className="native-control-gemt" role="status">Revisionshistorik er midlertidigt utilgængelig. Ændringer gemmes ikke.</p>}
      {revisionsKonflikt && (
        <p className="native-control-gemt" role="status">
          Ikke gemt — fladen er ændret et andet sted. Dine værdier står stadig her.
        </p>
      )}
      {gemtRevision !== null && !revisionsKonflikt && !revisionUtilgaengelig && (
        <p className="native-control-gemt" aria-live="polite">Gemt</p>
      )}
    </section>
  }
  if (spec.type === 'tree') {
    return <section className="native-rich native-tree" aria-label={spec.title || 'Struktur'}>
      <Heading title={spec.title} />
      <ul className="native-tree-liste">
        {spec.items.map((x, i) => <li key={`${x.name}-${i}`} className={`native-tree-item native-tree-${x.kind}`}
          aria-level={x.depth + 1} style={{ paddingLeft: `${x.depth * 16}px` }}>
          <span className="native-tree-navn">{x.name}</span>
          <span style={SKJULT_TIL_SKAERMLAESER}>{x.kind === 'dir' ? ' (mappe)' : ' (fil)'}</span>
          {x.note && <small className="native-tree-note">{x.note}</small>}
        </li>)}
      </ul>
    </section>
  }
  if (spec.type === 'diff') {
    return <section className="native-rich" aria-label={spec.title || 'Ændring'}>
      <Heading title={spec.title} />
      <DiffView oldText={spec.old} newText={spec.new} filename={spec.path} />
    </section>
  }
  if (spec.type === 'leverance-status') {
    // Ikon OG tekst pr. tilstand. Farve alene er ikke en etiket — den forsvinder
    // for en farveblind læser og i en kopi af skærmbilledet.
    return <section className="native-rich" aria-label={spec.title || 'Leverance'}>
      <Heading title={spec.title} />
      <ul className="native-leverance">
        {spec.items.map((x, i) => (
          <li key={`${x.label}-${i}`} className={`native-leverance-post er-${x.status}`}>
            <span className="native-leverance-status">
              {x.status === 'leveret' ? <CheckCircle2 size={14} aria-hidden="true" />
                : x.status === 'blokeret' ? <AlertTriangle size={14} aria-hidden="true" />
                : x.status === 'igang' ? <CircleAlert size={14} aria-hidden="true" />
                : <Info size={14} aria-hidden="true" />}
              {LEVERANCE_ETIKET[x.status]}
            </span>
            <div className="native-leverance-indhold">
              <span className="native-leverance-navn">{x.label}</span>
              {x.bevis && <small className="native-leverance-bevis">{x.bevis}</small>}
            </div>
          </li>
        ))}
      </ul>
    </section>
  }
  const q = spec.latitude !== undefined && spec.longitude !== undefined ? `${spec.latitude},${spec.longitude}` : spec.address
  const href = `https://www.openstreetmap.org/search?query=${encodeURIComponent(q)}`
  return <section className="native-rich native-card native-location" aria-label={spec.title || 'Lokation'}>
    <MapPin size={22} aria-hidden="true" /><div><Heading title={spec.title} />{spec.address && <p>{spec.address}</p>}<button type="button" onClick={() => openExternalUrl(href)}>Åbn kort</button></div>
  </section>
}
