import { TimingContext } from '../../lib/turnTiming'
import {isConsentGatedMapSource} from '../../lib/sanitize'
import { createContext, isValidElement, memo, useContext, useEffect, useMemo, useState } from 'react'
import { Globe, ListTodo, Bot, GitBranch, AlarmClock, Activity, FileCode } from 'lucide-react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import { unified } from 'unified'
import remarkParse from 'remark-parse'
import remarkRehype from 'remark-rehype'
import { toJsxRuntime } from 'hast-util-to-jsx-runtime'
import { Fragment, jsx, jsxs } from 'react/jsx-runtime'
import { stabilizeStreamingMarkdown } from '../../lib/streamingMarkdown'
import { enforceStructure } from '../../lib/enforceStructure'
import { scanFences } from '../../lib/fenceScanner'
import { stripToolEchoes } from '../../lib/stripToolEchoes'
import { blokEjerNoter, delIBlokke } from '../../lib/markdownBlokke'
import { safeLinkHref } from '../../lib/sanitize'
import { isCommitHref, linkifyRefs, refKind, refVaerdi, type RefKind } from '../../lib/linkifyRefs'
import { aabnRef } from '../../lib/refAabn'
import { openExternalUrl } from '../../lib/host'
import { ChatCodeBlock } from './ChatCodeBlock'
import { MermaidBlock, MermaidStreamingContext } from './MermaidBlock'
import { NativeRichBlock, parseNativeRichSpec } from './NativeRichBlock'
import { logFlade } from '../../lib/fladeLog'
import { STREAMING_TAIL_WORD_LIMIT, rehypeStreamingTextTail } from '../../lib/streamingTextTail'
import { mapMarkdownParts } from '../../lib/renderAckMapping'

const githubMark = new URL('../../assets/github.svg', import.meta.url).href

/** Markers inside parsed code nodes are examples, not failed surfaces. */
function harMarkoerUdenForKode(text: string): boolean {
  type Node = { type: string; value?: string; children?: Node[]; position?: { start?: { offset?: number }; end?: { offset?: number } } }
  const tree = unified().use(remarkParse).parse(text) as Node
  const ignored: Array<[number, number]> = []
  const pending = [tree]
  while (pending.length) {
    const node = pending.pop()!
    if ((node.type === 'inlineCode' || node.type === 'code') && node.value?.includes('```jarvis-ui')) {
      const start = node.position?.start?.offset
      const end = node.position?.end?.offset
      if (typeof start === 'number' && typeof end === 'number') ignored.push([start, end])
    }
    if (node.children) pending.push(...node.children)
  }
  ignored.sort((a, b) => a[0] - b[0])
  let pos = -1
  let index = 0
  while ((pos = text.indexOf('```jarvis-ui', pos + 1)) !== -1) {
    while (index < ignored.length && ignored[index]![1] <= pos) index++
    const span = ignored[index]
    if (!span || pos < span[0] || pos >= span[1]) return true
  }
  return false
}

/** Bærer `streaming` ned til `pre`-grenen.
 *
 *  30/10-2026 (Bjørn): «enten fejler fladerne ellers hænger de på flade
 *  forberedes». Placeholderen blev indført 29/10 mod at rå JSON blinkede frem
 *  under streaming — men den havde ingen udgang. På en PERSISTERET besked
 *  står den for evigt og påstår at noget er i gang, når intet er. Det er en
 *  løgn i grænsefladen, ikke en ventetilstand.
 *
 *  `MermaidStreamingContext` bærer allerede samme boolean, men navnet lyver om
 *  hvem der ejer den; en delt context med to betydninger er den slags kobling
 *  der senere knækker stille. Derfor en dedikeret. */
const FladeStreamingContext = createContext(false)
/** Beskedens blok-identitet, båret gennem kontekst frem for prop.
 *
 *  `MarkdownBlok` er `memo`-iseret, og at sende `blokId` ned som prop brød
 *  memoen (målt: frosne blokke blev re-parset ved hver delta). Kontekst
 *  rammer ikke memo-sammenligningen, så fladen kan få sin identitet uden at
 *  hele beskeden mister sin genbrug. */
const FladeBlokContext = createContext<string | undefined>(undefined)
/** Positionsbaseret id pr. blok — kun til flade-stemmer (række 83) når `blokId` mangler. */
const FladeStemmeBlokContext = createContext<string | undefined>(undefined)
type RenderSource = { turn: string; blockIndex: number; base: number; text: string; lead?: number }
const RenderSourceContext = createContext<RenderSource | null>(null)

/** Render markdown sikkert. INGEN rehype-raw → rå HTML renderes aldrig
 *  (XSS-guard mod fjendtligt tool-output). Links saniteres + åbnes eksternt.
 *
 *  Strukturel håndhævelse: enforceStructure() konverterer Jarvis' uvaner
 *  (inline `## Header`, lister og tabeller mast sammen på én linje) til ægte
 *  markdown-blokke FØR ReactMarkdown ser teksten. Fede etiketter bevares.
 *
 *  remarkBreaks FJERNET (2026-06-13): den gjorde ÉT newline til <br>, hvilket
 *  forstærkede HVER parse-fejl (især malformede tabeller) til en <br>-jammet
 *  mur = "kastet ind". GLM emitterer korrekte blanklinjer, og backend-
 *  normalizeren (markdown_structure) + enforceStructure genskaber struktur for
 *  de sjældne 0-newline-tilfælde — så remarkBreaks er nu overflødig og skadelig.
 *  (Den var et band-aid mod deepseeks single-\n-afsnit; rod-årsagen løses
 *  server-side i stedet.) */
// Stabile referencer: et nyt `components`-objekt eller plugin-array ved hver
// render ville få react-markdown til at bygge alt om, også uændrede blokke.
const PLUGINS = [remarkGfm, remarkMath, linkifyRefs]

// Tæller pr. note-nummer, så gentagne referencer til samme fodnote får unikke
// id'er efter remark-gfm's konvention (`fnref-N`, `fnref-N-2`, `fnref-N-3` …).
// Nulstilles ved starten af hver dokument-parse (`GlobalAst` og `MarkdownBlok`),
// så den ikke lækker mellem renders eller tests.
const fodnoteRefTaeller: Record<string, number> = {}
// `throwOnError: false` er ikke kosmetik: en ødelagt formel må ALDRIG vælte
// hele beskeden. KaTeX tegner så fejlen rødt i stedet, og resten af svaret
// står uændret. `strict: false` gør det samme for halvfærdige udtryk — mens
// svaret streames er `$e^{i\pi` en lovlig mellemtilstand.
const REHYPE_PLUGINS = [
  [rehypeKatex, { throwOnError: false, strict: false, output: 'html' }],
] as const
/** `pre`-grenen: kode, mermaid og flader.
 *
 *  Egen komponent fordi den kalder `useContext` — React's rules-of-hooks
 *  kræver et navn med stort begyndelsesbogstav. Lå hooken i en anonym
 *  `pre`-funktion, fejlede lint med 1 error (målt 30/10-2026), og CI kører lint.
 */
function Pre({ children, node }: {
  children?: React.ReactNode
  //: react-markdown giver kildenoden med. Dens startlinje er den eneste
  //: STABILE, host-genererede forskel mellem to flader i samme markdown-blok:
  //: `blokId` er fælles for dem alle, så uden linjen ville to identiske flader
  //: i én blok dele identitet (GPT's review 8/12-2026).
  node?: { position?: { start?: { line?: number; offset?: number }; end?: { offset?: number } } }
}) {
  // Hooken ligger FØR enhver betinget return. Lå den efter, ville antallet
  // af hooks skifte mellem renders og React ville rive hele beskeden ned —
  // den fejl der ser ud som om indholdet «forsvandt».
  const streaming = useContext(FladeStreamingContext)
  // Fladens plads blandt beskedens flader — uden den kan to identiske flader
  // i samme besked ikke skelnes, og de ville dele historik.
  const blokId = useContext(FladeBlokContext)
  const stemmeFallback = useContext(FladeStemmeBlokContext)
  const source = useContext(RenderSourceContext)
  if (!isValidElement(children)) return <pre>{children}</pre>
  const props = children.props as { className?: string; children?: unknown }
  const code = typeof props.children === 'string' ? props.children : String(props.children ?? '')
  const lang = /^language-([^\s]+)/.exec(props.className ?? '')?.[1] ?? ''
  // 6/10-2026: ```mermaid tegnes som diagram. Blokken venter til den er
  // færdig (se MermaidStreamingContext) — en uafsluttet fence kan ikke
  // parses, og et forsøg ville skifte blokken fra kode til diagram midt i
  // turen. Alt andet går til ChatCodeBlock som før.
  if (lang === 'mermaid') return <MermaidBlock code={code} />
  if (lang === 'jarvis-ui') {
    // Klientlog (25/10-2026, side-155f2dc398): her træffes beslutningen, og
    // før blev den truffet lydløst. Fire diagnoser i træk pegede forkert,
    // fordi der ikke var ét eneste spor af hvad grenen faktisk så.
    //
    // Der logges KUN her hvor grenen faktisk blev kørt. En fejl der betyder
    // at grenen aldrig nås (`no-pre-node`) kan denne log pr. definition ikke
    // se — den fanges i MarkdownBlok nedenfor.
    const spec = parseNativeRichSpec(code, streaming)
    logFlade({
      // 14/11-2026: «native-delvis» er en flade tegnet af en HALV blok. Den
      // skal kunne skelnes i loggen — ellers ville en delvis flade se ud som
      // en komplet, og næste fejlsøgning ville lede efter den forkerte fejl.
      udfald: spec ? (streaming && !code.trim().endsWith('}') ? 'native-delvis' : 'native') : 'parse-null',
      foer: '', efter: '',
      blok: code,
      className: props.className ?? '',
      lang,
      kode: code,
    })
    const fallbackNode = (() => {
    // 29/10-2026 (Bjørn): «kode boksen der udvider sig og så blink».
    //
    // Uden denne gren faldt en ufuldstændig flade til `ChatCodeBlock`, så
    // rå JSON stod på skærmen som om det var indhold. Persisterede
    // beskeder, replay og genindlæsning går ALDRIG gennem pacerens spring,
    // så de rammer ikke den vej der ellers løser problemet — de skal have
    // en placeholder her.
    // 30/10-2026 (Bjørn): «enten fejler fladerne ellers hænger de på flade
    // forberedes». To krav stod i konflikt: rå JSON i en kodeboks er dårligt
    // (29/10), og en ventetilstand der aldrig ender er også dårligt (30/10).
    // Begge er sande, så løsningen er en TREDJE vej — ikke et kompromis
    // mellem dem:
    //
    //   streaming  → «flade forberedes…». Påstanden er SAND her: blokken er
    //                ufuldstændig og bliver til en flade om lidt.
    //   færdig     → en stille note der siger hvad der faktisk skete. Ingen
    //                spinner (intet forberedes), ingen rå JSON (den er ikke
    //                indhold). Noten er dæmpet, ikke en fejlalarm — fladen
    //                fejlede, men svaret er intet i vejen med.
    if (streaming) {
      return (
        <div className="flade-pending" aria-live="polite">
          <span className="flade-pending-tekst">flade forberedes…</span>
        </div>
      )
    }
    return (
      <div className="flade-utilgaengelig" role="note">
        <span className="flade-utilgaengelig-tekst">Fladen kunne ikke tegnes</span>
      </div>
    )
    })()
    // DIL lag 4: NativeRichBlock ejer «sidst virkende» — også når det nyeste forsøg ikke kan
    // parses. Placeholderen/noten ovenfor bruges kun hvis der aldrig var en flade.
    const start = node?.position?.start?.offset
    const end = node?.position?.end?.offset
    const renderSource = source && typeof start === 'number' && typeof end === 'number'
      && start >= 0 && end > start && source.base + end <= source.text.length && source.base + (source.lead ?? 0) + start >= 0
      ? { turn: source.turn, blockIndex: source.blockIndex, start: source.base + (source.lead ?? 0) + start, end: source.base + (source.lead ?? 0) + end }
      : undefined
    return (
      <NativeRichBlock
        code={code}
        hostMessageIsStreaming={streaming}
        fallbackNode={fallbackNode}
        fladeInstans={blokId && node?.position?.start?.line ? `${blokId}#L${node.position.start.line}` : ''}
        fladeStemmeInstans={(blokId ?? stemmeFallback) && node?.position?.start?.line
          ? `${blokId ?? stemmeFallback}#L${node.position.start.line}`
          : ''}
        renderSource={renderSource}
      />
    )
  }
  return <ChatCodeBlock code={code} lang={lang} className={props.className} />
}

/** Halen animeres af CSS alene.
 *
 *  MÅLT 18/11-2026 i Chromium: et JS-lag oven på CSS'en gav TO animationer på
 *  samme element. CSS'en er den eneste animationskilde; JS her styrer kun
 *  IDENTITET og levetid, aldrig opacity/color/transform.
 *
 *  Genstarter (MÅLT 20/11-2026): react-markdown nøgler børn `<tagName>-<antal>`.
 *  Dengang kun de tre sidste ord var pakket ind, rykkede hvert nyt ord alle
 *  tre ét trin ned, React genmonterede dem, og HVERT ord animerede op til tre
 *  gange (ord2: 3 opacity- og 3 color-starter). Nu pakker transformen alle
 *  afsluttede ord ind, så hvert ord har en stabil nøgle og en stabil node.
 *
 *  Derfor fryser komponenten sin RÆKKEFØLGE og sine varigheder ved første
 *  render: et ord der vokser («o» → «or») skal ikke starte animationen forfra.
 *
 *  Klassen derimod slippes i samme øjeblik ordet forlader «de sidste tre» —
 *  se kommentaren ved `!erHale` nedenfor. At lade animationen køre færdigt
 *  ude i baggrunden hobede ordene sig op til en farveblok, fordi halen er tre
 *  ord men animationen varer ~160 ms (målt 23/11-2026).
 */
type StreamingWordProps = React.HTMLAttributes<HTMLSpanElement> & {
  node?: unknown
  'data-stream-part-key'?: string
  'data-stream-tail-order'?: string | number
}

/** Rækkefølge inden for ÉT commit: ord der monteres sammen forskydes, et enkelt
 *  nyt ord starter straks (order 0) i stedet for at vente 2× forskydningen. */
let batchOrder = 0
let batchOpen = false
function naesteBatchOrder(): number {
  if (!batchOpen) {
    batchOpen = true
    batchOrder = 0
    queueMicrotask(() => { batchOpen = false })
  }
  return batchOrder++
}

function StreamingWord({ node: _node, ...props }: StreamingWordProps) {
  const erHale = typeof props.className === 'string' && props.className.includes('streaming-word-tail')
  const [frossen] = useState(() => ({
    className: props.className,
    style: props.style,
    order: erHale ? Math.min(naesteBatchOrder(), STREAMING_TAIL_WORD_LIMIT - 1) : 0,
  }))
  const [faerdig, setFaerdig] = useState(false)
  if (!erHale && !frossen.className?.includes('streaming-word-tail')) {
    return <span {...props} />
  }
  // Ordet er ude af halen. Farve-animationen må ikke køre videre her.
  //
  // MÅLT 23/11-2026 (Bjørn: «farven i ord for ord animationen er næsten en hel
  // linje af gang i den nuværende version»): halen er tre ord, men animationen
  // varer `color-duration + delay` ≈ 160 ms, og ved 400 tegn/s forlader 76 ord
  // i sekundet halen. Hvert forladt ord blev derfor hængende i accentfarve
  // 160 ms endnu — op til 6 ord på den ægte flade, 12 i regnestykket ved fuld
  // rate. Det er farveblokken Bjørn ser vandre.
  //
  // Slutfarven er brødtekstens egen `--fg-1`, så ordet lander dér hvor
  // animationen ville have endt. Prisen er et farvespring på de ord der
  // forlader halen tidligt; ved høj rate sker det inden for ét tick.
  if (!erHale || faerdig) {
    return <span {...props} className="streaming-word-settled">{props.children}</span>
  }
  return (
    <span
      {...props}
      className={frossen.className}
      data-stream-tail-order={frossen.order}
      style={{ ...frossen.style, '--streaming-tail-order': frossen.order } as React.CSSProperties}
      onAnimationEnd={(e) => { if (e.animationName === 'streaming-word-color') setFaerdig(true) }}
    />
  )
}

// The parsed markdown node supplies a source offset. Only a glyph belonging to
// the measured delta can acknowledge it. Never measure a button or a tool card.
function measuredElement(tag: 'p' | 'h1' | 'h2' | 'h3' | 'h4' | 'h5' | 'h6' | 'li') {
  return function MeasuredElement({ node, ...props }: React.HTMLAttributes<HTMLElement> & { node?: AstNode }) {
    const source = useContext(RenderSourceContext)
    const timing = useContext(TimingContext)
    const Tag = tag
    const start = node?.position?.start?.offset
    function mounted(root: HTMLElement | null) {
      if (!root || !source || !timing || start == null) return
      const first = root.textContent?.trimStart()[0]
      if (!first) return
      const from = source.base + start
      const offset = source.text.indexOf(first, from)
      if (offset >= from && timing.matches(source.turn, source.blockIndex, offset + (source.lead ?? 0))) {
        timing.mounted(root)
      }
    }
    return <Tag {...props} ref={timing && source ? mounted : undefined} />
  }
}

const KOMPONENTER = {
  img: ({node: _node, src, alt, ...props}) => isConsentGatedMapSource(src || '')
    ? <span>{alt || 'Kort'} — brug kortfladens samtykkeknap</span>
    : <img {...props} src={src} alt={alt} />,
  // Navnet SKAL starte med stort: `useContext` kaldes indeni, og React's
  // rules-of-hooks afviser en hook i en funktion der ikke ligner en komponent.
  // Målt 30/10-2026 — lint fejlede på `pre` med 1 error, og CI kører lint.
  pre: Pre,
  'jarvis-stream-word': StreamingWord,
  // Fodnote-referencen: remark-gfm lægger backreference-linket (`↩`) ind med
  // href `#user-content-fnref-N`, men giver ikke selv `<sup>` det id den peger
  // på. Målt 30/11-2026: uden id'et er `↩` et dødt link — det ser klikbart ud
  // og gør ingenting. Id'et udledes af barnets href, så kun en fodnote-`sup`
  // får det; en almindelig `sup` (x², ordmærker) røres ikke.
  //
  // Målt 1/12-2026: to fejl i den første udgave. (1) `node`-proppen fra
  // remark-rehype lækkede ud som `node="[object Object]"` i hel-parse-vejen,
  // fordi `{...props}` spredte den — `StreamingWord` destrukturerer den ud,
  // det skal `sup` også. (2) Når samme note refereres to gange, fik begge
  // reference-`sup`'er det SAMME id `user-content-fnref-N` — en duplikat.
  // remark-gfm's egen konvention for gentagne referencer er `fnref-N`,
  // `fnref-N-2`, `fnref-N-3` … — en tæller pr. note-nummer giver det samme.
  sup: ({ children, node: _node, ...props }) => {
    const barn = (Array.isArray(children) ? children[0] : children) as
      | { props?: { href?: unknown } }
      | undefined
    const href = barn?.props?.href
    const nr = typeof href === 'string' ? /^#user-content-fn-(\d+)$/.exec(href) : null
    let id: string | undefined
    if (nr) {
      const n = nr[1]!
      const k = (fodnoteRefTaeller[n] = (fodnoteRefTaeller[n] ?? 0) + 1)
      id = k === 1 ? `user-content-fnref-${n}` : `user-content-fnref-${n}-${k}`
    }
    return (
      <sup {...props} {...(id ? { id } : {})}>
        {children}
      </sup>
    )
  },
  a: ({ href, children }) => {
    const safe = href ? safeLinkHref(href) : null
    if (!safe) return <span>{children}</span>
    // 25/10-2026 (Bjørn): et link skal kunne SES, ikke kun rammes. Et lille
    // ikon foran gør referencer genkendelige på et blik — også når de står som
    // en grå kode-badge midt i en sætning, hvor blå farve ikke bærer alene.
    //
    // 27/10-2026 (Bjørn): ikonet valgte før kun mellem «side-opgave», «commit»
    // og «eksternt». Agent-, worktree-, wake-, run- og fil-referencer fandtes
    // ikke i den tabel, så de faldt igennem til globe-ikonet — eller til
    // ingenting. Nu afgør `refKind` både ikon, klasse og klikmål ét sted.
    const kind = refKind(safe)
    const vaerdi = kind ? refVaerdi(safe) : null
    const anker = !kind && /^#[\w-]+$/.test(safe)
    const ekstern = /^https?:/i.test(safe)
    const commit = isCommitHref(safe)
    const klasse = kind
      ? `ref-link ref-link--${kind}`
      : commit
        ? 'ref-link ref-link--commit'
        : ekstern
          ? 'ref-link ref-link--external'
          : 'ref-link'
    return (
      <a
        href={safe}
        className={klasse}
        rel="noopener noreferrer"
        onClick={(e) => {
          e.preventDefault()
          // 27/10-2026: disse id'er har ingen URL — de bor i et panel. Klikket
          // sender en CustomEvent (se lib/refAabn.ts) i stedet for
          // openExternal, som ville fejle på det interne scheme.
          if (kind && vaerdi) {
            aabnRef(kind, vaerdi)
            return
          }
          // Samme-dokument-anker (fodnote): ingen URL at åbne — scroll til målet.
          if (anker) {
            document.getElementById(safe.slice(1))?.scrollIntoView?.({ block: 'center' })
            return
          }
          openExternal(safe)
        }}
      >
        {ikonFor(kind, commit, ekstern)}
        {children}
      </a>
    )
  },
} as Components

/** Ikonet foran en reference. Én tabel, så et nyt id ikke kan få et tilfældigt
 *  ikon fordi nogen glemte en gren. */
function ikonFor(kind: RefKind | null, commit: boolean, ekstern: boolean) {
  switch (kind) {
    case 'sideopgave':
      return <ListTodo size="0.85em" aria-hidden="true" className="link-todo" />
    case 'agent':
      return <Bot size="0.85em" aria-hidden="true" className="link-agent" />
    case 'worktree':
      return <GitBranch size="0.85em" aria-hidden="true" className="link-worktree" />
    case 'wake':
      return <AlarmClock size="0.85em" aria-hidden="true" className="link-wake" />
    case 'run':
      return <Activity size="0.85em" aria-hidden="true" className="link-run" />
    case 'fil':
      return <FileCode size="0.85em" aria-hidden="true" className="link-fil" />
    default:
      break
  }
  if (commit) return <img src={githubMark} alt="" aria-hidden="true" className="link-github" />
  if (ekstern) return <Globe size="0.85em" aria-hidden="true" className="link-globe" />
  return null
}

/** Ulige antal ```-hegn = et hegn er stadig åbent (streaming-tilstand). */
export function harAabentHegn(tekst: string): boolean {
  return ((tekst.match(/```/g) ?? []).length % 2) === 1
}

/** Fjerner fodnote-sektionen fra én blok. Kun ÉN blok må eje noterne — se
 *  `delIBlokke`: de øvrige blokke bærer definitionen for at referencerne kan
 *  slå op i den, men må ikke gentage sektionen. */
const dropFodnoteSektion = () => (tree: { children?: unknown[] }) => {
  if (!Array.isArray(tree.children)) return
  tree.children = tree.children.filter((n) => {
    const el = n as { tagName?: string; properties?: Record<string, unknown> }
    return !(el?.tagName === 'section' && el.properties?.dataFootnotes != null)
  })
}

/** Én dokument-global parse til Code Mode. Samme kæde som ReactMarkdown selv
 *  bygger (`react-markdown/lib/index.js:269-273`), så semantikken er identisk.
 *
 *  `rehypeStreamingTextTail` er IKKE med her: ordhalen er præsentation og
 *  køres kun på den levende gruppe. `rehypeKatex` er derimod dokument-global —
 *  en formel er ikke bundet til en præsentationsblok. */
const GLOBAL_PROCESSOR = unified()
  .use(remarkParse)
  .use(PLUGINS as never)
  .use(remarkRehype, { allowDangerousHtml: true })
  .use(REHYPE_PLUGINS as never)

type AstNode = {
  type: string
  children?: AstNode[]
  position?: { start?: { offset?: number } }
}

/** Topniveau-elementer bliver præsentationsblokke; tekst-noderne mellem dem
 *  (linjeskift) hænger på den foregående gruppe, så gruppen er selvstændig. */
function delIGrupper(children: AstNode[]): AstNode[][] {
  const ud: AstNode[][] = []
  for (const n of children) {
    if (n.type === 'element' || ud.length === 0) ud.push([n])
    else ud[ud.length - 1]!.push(n)
  }
  return ud
}

const JSX_OPTS = { Fragment, jsx, jsxs, components: KOMPONENTER, passNode: true } as never

// Keep the normal renderer identical when the owner hasn't armed a measurement.
const TIMED_JSX_OPTS = { Fragment, jsx, jsxs, passNode: true, components: {
  ...KOMPONENTER,
  p: measuredElement('p'), li: measuredElement('li'),
  h1: measuredElement('h1'), h2: measuredElement('h2'), h3: measuredElement('h3'),
  h4: measuredElement('h4'), h5: measuredElement('h5'), h6: measuredElement('h6'),
} } as never

/** Code Mode: én global AST, skåret i præsentationsblokke.
 *
 *  Fodnoternes identitet, nummerering, referencer og definitioner er
 *  dokument-globale egenskaber; præsentationsblokken er en visningsegenskab.
 *  Per-blok-parse kan ikke levere begge: for at få global nummerering skulle
 *  hver blok have hele definitionssættet som præfiks, og så ændrer ALLE
 *  blokkes tekst sig når en definition ankommer sent — hvilket remounter dem.
 *  Derfor parses dokumentet ÉN gang, og resultatet skæres ved topniveau.
 *
 *  Identiteten er `blokId` (raekkeModel'ens eksisterende blok-identitet) plus
 *  gruppens POSITION i topniveau-listen.
 *
 *  MÅLT 30/11-2026: en offset-baseret nøgle (`position.start.offset`) holder
 *  IKKE. Da paragraf 1 voksede, flyttede paragraf 2's start-offset sig, og
 *  paragraf 2 fik dermed en ny nøgle og blev remountet — præcis den fejl
 *  identiteten skulle forhindre. Positionen er derimod stabil gennem
 *  tekstvækst, fordi vækst tilføjer eller forlænger det SIDSTE element;
 *  positioner før det er uændrede. To identiske paragraffer får hver sin
 *  nøgle fordi positionen er unik. Der oprettes ingen ny lifecycle-model;
 *  nøglen forankrer i den eksisterende. */
function GlobalAst({ md, streaming, hale, blokId }: {
  md: string
  streaming: boolean
  hale: boolean
  blokId?: string
}) {
  const timing = useContext(TimingContext)
  const source = useContext(RenderSourceContext)
  const opts = source && timing?.owns(source.turn, source.blockIndex) ? TIMED_JSX_OPTS : JSX_OPTS
  const grupper = useMemo(() => {
    const træ = GLOBAL_PROCESSOR.runSync(GLOBAL_PROCESSOR.parse(enforceStructure(md))) as AstNode
    return delIGrupper(træ.children ?? [])
  }, [md])
  // Nulstil fodnote-tælleren før hver render, så gentagne referencer får
  // unikke id'er inden for DETTE dokument — ikke på tværs af renders.
  for (const k of Object.keys(fodnoteRefTaeller)) delete fodnoteRefTaeller[k]
  const sidste = grupper.length - 1
  return (
    <FladeStreamingContext.Provider value={streaming}>
      <MermaidStreamingContext.Provider value={streaming}>
        {grupper.map((noder, i) => {
          // Ordhalen muterer træet, så den levende gruppe får sin egen kopi —
          // de frosne grupper skal kunne genbruges uændret fra memoen.
          const levendeGruppe = hale && i === sidste
          const brug = levendeGruppe
            ? (JSON.parse(JSON.stringify(noder)) as AstNode[])
            : noder
          const træ: AstNode = { type: 'root', children: brug }
          if (levendeGruppe) rehypeStreamingTextTail({})(træ as never)
          return (
            <Fragment key={`${blokId ?? 'md'}:${i}`}>
              {toJsxRuntime(træ as never, opts)}
            </Fragment>
          )
        })}
      </MermaidStreamingContext.Provider>
    </FladeStreamingContext.Provider>
  )
}

/** Én blok markdown. Memoiseret på strengen: en færdig blok parses én gang. */
export const MarkdownBlok = memo(function MarkdownBlok({
  md,
  streaming = false,
  hale = streaming,
  dropFootnotes = false,
}: {
  md: string
  streaming?: boolean
  /** Se `dropFodnoteSektion` — kun den blok der ejer noterne må vise dem. */
  dropFootnotes?: boolean
  /** Ordhalen kører også efter streamens slutning (`HALE_AFVIKLING_MS`) — uden
   *  at fladernes streaming-kontekst gør det. Standard: følger `streaming`. */
  hale?: boolean
}) {
  // 29/9-2026: en frossen blok har stabil tekst, så strukturarbejdet skal
  // følge blokkens levetid i stedet for at genkøre på hele streamets historie.
  const struktureret = useMemo(() => enforceStructure(md), [md])
  const rehypePlugins = useMemo(() => {
    const basis = hale ? [...REHYPE_PLUGINS, [rehypeStreamingTextTail, {}]] : [...REHYPE_PLUGINS]
    return dropFootnotes ? [...basis, dropFodnoteSektion] : basis
  }, [hale, dropFootnotes])
  // De to udfald `pre`-grenen ALDRIG kan se (25/10-2026, side-155f2dc398):
  //
  //   wrong-lang  — blokken HAR en fence med jarvis-ui, men linjen er ikke
  //                 præcis «```jarvis-ui». Det er den maste form
  //                 («```jarvis-ui {json}»), hvor JSON'en lægges i
  //                 info-stringen og forsvinder — kodeblokken bliver TOM.
  //   no-pre-node — «jarvis-ui» står i teksten uden nogen fence. Blokken
  //                 bliver aldrig et <pre>, så `pre`-grenen ser den ikke.
  useEffect(() => {
    if (!struktureret.includes('jarvis-ui')) return
    const spans = scanFences(struktureret)
    const fence = spans.map((span) => struktureret.slice(span.start, span.end).split('\n', 1)[0] ?? '')
      .find((line) => line.trimStart().startsWith('```jarvis-ui'))
    // Et åbent hegn er en streaming-tilstand, ikke et render-udfald: log først
    // den afsluttende tilstand (5/11-2026: 42 wrong-lang = én besked).
    if (harAabentHegn(struktureret)) return
    if (!fence) {
      // An unfinished inline-code span may still enclose the marker. Diagnose
      // only once the containing Markdown block has settled.
      if (streaming) return
      // no-pre-node kræver et ægte ```jarvis-ui-hegn der bare ikke står på
      // linjestart; ren prosa-omtale af ordet er støj (39 linjer = én besked).
      let previous = 0
      let udenForHegn = ''
      for (const span of spans) {
        udenForHegn += struktureret.slice(previous, span.start)
        previous = span.end
      }
      udenForHegn += struktureret.slice(previous)
      if (!harMarkoerUdenForKode(udenForHegn)) return
      logFlade({ udfald: 'no-pre-node', foer: '', efter: struktureret,
        blok: struktureret, className: '', lang: '', kode: '' })
      return
    }
    if (fence.trim() !== '```jarvis-ui') {
      logFlade({ udfald: 'wrong-lang', foer: '', efter: struktureret,
        blok: struktureret, className: '', lang: '', kode: '' })
    }
  }, [struktureret, streaming])
  return (
    <FladeStreamingContext.Provider value={streaming}>
      <MermaidStreamingContext.Provider value={streaming}>
        <ReactMarkdown remarkPlugins={PLUGINS} rehypePlugins={rehypePlugins as never} components={KOMPONENTER}>{struktureret}</ReactMarkdown>
      </MermaidStreamingContext.Provider>
    </FladeStreamingContext.Provider>
  )
})

/** Hvor længe halen får lov at løbe færdig når streamen slutter. Længere end
 *  den langsomste variants landing (Normal 426 ms), kortere end et blik. Teksten
 *  er HELE tiden fuldt synlig — dette holder intet tilbage, det afbryder bare
 *  ikke de sidste ords animation ved at skifte til færdig-render. */
export const HALE_AFVIKLING_MS = 500

export function MarkdownRenderer({ text, streaming, hale = streaming, bevarBlokke = false, blokId, fladeStemmeFallback, ackTurn, streamIndex, ackLead }: {
  text: string
  streaming: boolean
  /** Ruller teksten stadig? Sand mens paceren indhenter efter `message_stop`.
   *  Standard: følger `streaming`, så en persisteret besked aldrig farves. */
  hale?: boolean
  /** Code Mode: hold blok-opdelingen stabil efter streamens slutning, så
   *  svarparagraffen beholder sin komponent- og DOM-identitet.
   *
   *  MÅLT 30/11-2026 (isolerede kontroller A/B/C): det er BLOK-STRUKTUREN
   *  (N nøglede blokke → én unøglet), ikke rehype-plugin-sættet, der
   *  remounter `<p>`. Med stabil blok-struktur overlever paragraffen også når
   *  plugin-sættet skifter; med skiftende blok-struktur remountes den.
   *  Udeladt = den gamle adfærd (ét samlet parse ved slutning), som Chat Mode
   *  og de øvrige flader beholder. */
  bevarBlokke?: boolean
  /** Code Mode: beskedens blok-identitet — se `GlobalAst`. */
  blokId?: string
  /** Positionsbaseret id der KUN må bære flade-stemmen (række 83), aldrig revisioner. */
  fladeStemmeFallback?: string
  ackTurn?: string
  /** Antal indledende blanktegn der er fjernet fra `text` før visning: serverens offsets gælder den rå tekst. */
  ackLead?: number
  streamIndex?: number
}) {
  // Afvikling: hale true→false i samme instans. Afledt tilstand under
  // render (ikke i en effekt), så der ikke nås en færdig-render imellem, som
  // ville afmontere de sidste ord midt i deres animation.
  //
  // MÅLT 20/11-2026 (Bjørn: «Kan det passe farven forsvinder fra ord
  // animationen efter hoveds fold?»): kanten fulgte `streaming`, som bliver
  // falsk ved `message_stop`. Paceren fortsætter bagefter — `usePacedBlocks`
  // har `active = live || harVaeretLive`, og den kan indhente ~900 tegn på
  // ~1 s. Halen døde derfor 500 ms inde i udrulningen, og de sidste ord
  // landede uden ankomstfarve. `hale` bærer den ægte tilstand: ruller teksten?
  const [forrigeHale, setForrigeHale] = useState(hale)
  const [afvikler, setAfvikler] = useState(false)
  if (forrigeHale !== hale) {
    setForrigeHale(hale)
    setAfvikler(forrigeHale && !hale)
  }
  useEffect(() => {
    if (!afvikler) return
    const id = setTimeout(() => setAfvikler(false), HALE_AFVIKLING_MS)
    return () => clearTimeout(id)
  }, [afvikler])
  const levende = hale || afvikler
  const md = useMemo(() => {
    const stabilized = streaming ? stabilizeStreamingMarkdown(text) : text
    return stripToolEchoes(stabilized)
  }, [text, streaming])

  // Målepunkt 1 — «teksten før og efter stabilizeStreamingMarkdown».
  //
  // Den hører HER og ikke i den enkelte blok: `foer` er hele den rå tekst, og
  // at sende den ned som prop brød `memo` på MarkdownBlok, så frosne blokke
  // blev re-parset ved hver delta. Det blev målt som en regression af de to
  // performance-vagter i MarkdownRenderer.streaming.test.tsx — 60 grønne blev
  // 58. Effekten her kører kun når stabiliseringen FAKTISK ændrede noget i en
  // jarvis-ui-blok, så den koster intet i den normale vej.
  useEffect(() => {
    if (!streaming) return
    const stabilized = stabilizeStreamingMarkdown(text)
    if (stabilized === text) return
    // Åbent hegn = stabiliseringen lukkede det midt i streamingen; ikke et udfald.
    if (harAabentHegn(text)) return
    if (!text.includes('jarvis-ui') && !stabilized.includes('jarvis-ui')) return
    const harFladeHegn = scanFences(text).some((span) =>
      /^ {0,3}(?:`{3,}|~{3,})jarvis-ui(?:[ \t]|$)/.test(text.slice(span.start).split('\n', 1)[0] ?? ''))
    if (!harFladeHegn) return
    logFlade({
      udfald: 'wrong-lang',
      foer: text.slice(-2000), efter: stabilized.slice(-2000),
      blok: '', className: '', lang: '', kode: '',
    })
  }, [text, streaming])
  // Under streaming: blokke, så kun den sidste (levende) parses ved hver
  // delta (lib/markdownBlokke). Færdig tekst: ét samlet parse — det er den
  // endelige gengivelse, og blokdelingen skal aldrig kunne ændre den.
  const blokke = useMemo(
    () => ((levende && !bevarBlokke) ? delIBlokke(md) : null),
    [md, levende, bevarBlokke],
  )
  // Stabilisation may append closing Markdown delimiters. Original offsets
  // remain exact for a node entirely inside the unchanged prefix; the node
  // boundary check below excludes every added character and altered surface.
  const source = ackTurn && Number.isSafeInteger(streamIndex) && streamIndex! >= 0 && md.startsWith(text)
    ? { turn: ackTurn, blockIndex: streamIndex!, base: 0, text, lead: ackLead ?? 0 } : null
  // Code Mode: dokument-global AST — se `GlobalAst`. Alle hooks er kørt.
  if (bevarBlokke) {
    return (
      <FladeBlokContext.Provider value={blokId}><FladeStemmeBlokContext.Provider value={fladeStemmeFallback}>
        <RenderSourceContext.Provider value={source && enforceStructure(md) === md ? source : null}>
          <GlobalAst md={md} streaming={streaming} hale={hale} blokId={blokId} />
        </RenderSourceContext.Provider>
      </FladeStemmeBlokContext.Provider></FladeBlokContext.Provider>
    )
  }
  if (!blokke) {
    return (
      <FladeBlokContext.Provider value={blokId}><FladeStemmeBlokContext.Provider value={fladeStemmeFallback}>
        <RenderSourceContext.Provider value={source && enforceStructure(md) === md ? source : null}>
          <MarkdownBlok md={md} />
        </RenderSourceContext.Provider>
      </FladeStemmeBlokContext.Provider></FladeBlokContext.Provider>
    )
  }
  // Kun den SIDSTE blok er levende — de øvrige er frosne og færdige. Det er
  // samme antagelse delIBlokke selv bygger på (kun halen parses igen). Derfor
  // må et diagram i en frossen blok gerne tegnes straks, mens halen venter.
  const sidste = blokke.length - 1
  // Noterne vises i den blok der citerer dem — kun den må beholde sektionen.
  const noterEjer = blokke.findIndex((b) => blokEjerNoter(b))
  const positions = source ? mapMarkdownParts(md, blokke) : null
  return (
    <FladeBlokContext.Provider value={blokId}><FladeStemmeBlokContext.Provider value={fladeStemmeFallback}>
      {blokke.map((b, i) => {
        const mapped = source && positions && enforceStructure(b) === b ? { ...source, base: positions[i]! } : null
        return <RenderSourceContext.Provider key={i} value={mapped}>
          <MarkdownBlok md={b} streaming={streaming && i === sidste}
            hale={levende && i === sidste} dropFootnotes={i !== noterEjer} />
        </RenderSourceContext.Provider>
      })}
    </FladeStemmeBlokContext.Provider></FladeBlokContext.Provider>
  )
}

function openExternal(url: string): void { openExternalUrl(url) }
