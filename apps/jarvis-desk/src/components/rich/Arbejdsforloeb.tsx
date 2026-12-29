import { blockKeys } from './blockKeys'
import { annotationFor } from '../../lib/roundAnnotations'
/**
 * Fælles arbejdsrunder og synteser til turens præsentation i Chat og Code.
 * Rundernes indhold bruger de eksisterende værktøjs- og markdownkomponenter;
 * svar og leverede flader ejes af den fælles turpræsentation.
 */
import { memo, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ChevronDown, type LucideIcon } from 'lucide-react'
import { FoldPil, TitelCrossfade } from './TurHoved'
import { formatTid } from './LabelSkift'
import type { ContentBlock } from '../../lib/sseProtocol'
import type { ApiConfig } from '../../lib/api'
import { opdel, type ArbejdsElement } from '../../lib/raekkeModel'
import { roundLineKey } from '../../lib/roundPresentation'
import { SKILL_VAERKTOEJER } from '../../lib/skillLinje'
import { laesTitelVariant } from '../../lib/titelVariant'
import { lookupTool } from '../../lib/toolRegistry'
import { describeTool, egenBeskrivelse as toolDescription, erInterntVaerktoejsnavn, subjectFromInput, summarizeRound, summerDiff } from '../../lib/toolRound'
import { arbejdsTrin, trinMeta } from '../../lib/rundeTrin'
import { isMeaningfulStatus } from '../../lib/chatFlowModel'
import { diffFraResultat, diffStat } from '../../lib/diffStat'
import { visKommando } from './KommandoDetalje'
import { samletTitel } from './samletTitel'
import { useBashTitel } from './useBashTitel'
import { TerminalKald } from './KaldFold'
import { postFor, kropFor } from './raekkeKroppe'
import { erUnderagent } from '../../lib/agentKald'
import { BlocksRenderer, turnAnnotations } from './BlocksRenderer'
import { MarkdownRenderer } from './MarkdownRenderer'
import { useFoldPosition } from './useFoldPosition'
import { JarvisRing } from '../shell/JarvisRing'
import { RullendeCifre, RullendeUr } from '../feedback/RullendeTal'
import { synthesisPreview } from '../../lib/synthesisPreview'
import { useCodeCollapsePresence } from './useCodeCollapsePresence'

/** Fold-pilen bor nu i TurHoved.tsx, så code og chat deler ÉN definition. */

/** `+N −M` på en række der har ændret en fil — KUN den side der faktisk har
 * ændringer. Bjørn 15/11-2026: «hvis den ene er 0 skal den ikk vises … hvis
 * det kun er indsættelser X+ eller hvis det er fjernelse X- … vis diffen er
 * begge dele».
 *
 * Samme regel som `ArtifactsView` bruger på artefaktlisten. Et `+0` er ikke et
 * tal om arbejdet: en række der kun slettede linjer skal ikke se ud som om den
 * også skrev nye. Er begge nul, tegnes intet — rækken handlede om noget andet,
 * og `diffFraResultat` returnerer `0/0` som et MÅLT svar (ikke som «ingen
 * data»), så det tilfælde findes i praksis.
 *
 * `git-add`/`git-del` er desks egne, pinnet af tokens.test.ts og brugt fem
 * steder i forvejen (ToolCard, ToolGroupCard, ReviewPanel, ArtifactsView). Vi
 * låner dem — rækkevisningen skal ikke have sin egen grønne og røde. */

/** Et diff-tal der ruller som uret (Bjørn 18/11-2026: «kan de gøres
 *  rullende? lige som timeren?»). Retningen følger ændringen, så hjulet
 *  ruller ned hvis tallet falder — samme regel som token-tælleren.
 *
 *  `+`/`−` står UDEN om `RullendeCifre`: de er notation, ikke tal, og
 *  `.rullende .tegn` ville male dem grå. Inde i `git-add`/`git-del` beholder
 *  de rækkens grønne/røde. Hjulene arver heller ikke farven af sig selv —
 *  `.rullende` sætter `color: var(--fg-2)`, så `raekkevisning.css` binder
 *  `.hjul-ciffer` til `--rv-tilf`/`--rv-fjern` eksplicit. */
function RullendeDiffTal({ vaerdi }: { vaerdi: number }) {
  const forrige = useRef(vaerdi)
  const retning: 'op' | 'ned' = vaerdi >= forrige.current ? 'op' : 'ned'
  useEffect(() => {
    forrige.current = vaerdi
  }, [vaerdi])
  return <RullendeCifre tekst={String(vaerdi)} retning={retning} />
}

function DiffStat({ add, del }: { add: number; del: number }) {
  if (add <= 0 && del <= 0) return null
  const linjer = (n: number) => `${n} ${n === 1 ? 'linje' : 'linjer'}`
  const label = [
    add > 0 ? `tilføjet ${linjer(add)}` : null,
    del > 0 ? `fjernet ${linjer(del)}` : null,
  ].filter(Boolean).join(', ')
  return (
    <span className="rv-diffstat" aria-label={label}>
      {add > 0 && (
        <span className="git-add">
          +<RullendeDiffTal vaerdi={add} />
        </span>
      )}
      {add > 0 && del > 0 ? ' ' : null}
      {del > 0 && (
        <span className="git-del">
          −<RullendeDiffTal vaerdi={del} />
        </span>
      )}
    </span>
  )
}

const Syntese = memo(function Syntese({ tekst, streaming, hale, blokId, ackTurn, streamIndex, ackLead, visHeleSynteser }: {
  tekst: string; streaming: boolean; hale?: boolean; visHeleSynteser?: boolean
  /** Sektionens eksisterende blok-identitet fra `raekkeModel.noegle` — se
   *  `MarkdownRenderer.blokId`. Uden den deler alle synteser nøglen «md». */
  blokId?: string; ackTurn?: string; streamIndex?: number; ackLead?: number
}) {
  const shown = visHeleSynteser ? tekst : synthesisPreview(tekst)
  return <div className="rv-mellem" data-synthesis-truncated={shown !== tekst ? 'true' : undefined}><MarkdownRenderer text={shown} streaming={streaming} hale={hale} bevarBlokke blokId={blokId} ackTurn={ackTurn} streamIndex={streamIndex} ackLead={ackLead} /></div>
})

function Raekke({
  Ikon, slags, sum, krop, koerer, fejl, tanke, mrkat, kind,
}: {
  Ikon: LucideIcon
  /** Kort etiket foer sammenfatningen. Udelades naar raekken ER sit eget
   *  emne — progress-sporet viser vaerktoejets ikon og emnet i stedet for et
   *  navn for handlingen (Bjoern 23/9-2026: «Koerer kommando skal helt vaek»). */
  slags?: string
  sum: React.ReactNode
  krop?: React.ReactNode
  koerer?: boolean
  fejl?: boolean
  tanke?: boolean
  /** Lille etiket yderst — «subagent». Kun naar den betyder noget. */
  mrkat?: string
  /** Resultatformen fra navnekortet (`postFor`). Farver KUN glyffen — aldrig
   *  rækken: de to malede flader (siden, brugerboblen) er dét der holder
   *  visningen rolig. Farve på blæk er ikke en flade; farve på rækken ville
   *  være det. Rækkefølgen bliver en farvekodet margen man scanner med øjet. */
  kind?: string
}) {
  const [aaben, setAaben] = useState(false)
  const foldRef = useRef<HTMLDivElement>(null)
  const huskFold = useFoldPosition(foldRef, aaben)
  const foldbar = krop != null
  return (
    <div
      ref={foldRef}
      className="rv-r"
      {...(foldbar ? { 'data-foldbar': '' } : {})}
      {...(aaben ? { 'data-aaben': '' } : {})}
      {...(koerer ? { 'data-koerer': '' } : {})}
      {...(fejl ? { 'data-fejl': '' } : {})}
      {...(tanke ? { 'data-tanke': '' } : {})}
      {...(kind ? { 'data-kind': kind } : {})}
      {...(foldbar
        ? { role: 'button', tabIndex: 0, 'aria-expanded': aaben, onClick: () => { huskFold(); setAaben((v) => !v) },
            onKeyDown: (e: React.KeyboardEvent) => {
              if (e.target !== e.currentTarget || (e.key !== 'Enter' && e.key !== ' ')) return
              e.preventDefault(); huskFold(); setAaben((v) => !v)
            } }
        : {})}
    >
      <div className="rv-hoved">
        {/* Rigtigt ikon pr. vaerktoej fra TOOL_REGISTRY — en `read_file` og en
            `web_search` saa ens ud da alle raekker delte den samme tekst-glyf.
            Paa hover falmer ikonet ud og en chevron ind over 100ms; ingen
            raekke-fill, praecis som forlaegget (DisclosureRow.module.css:63). */}
        <span className="rv-ikon" aria-hidden="true">
          <Ikon className="rv-glyf" size={13} strokeWidth={1.75} />
          <Ikon className="rv-ikon-glimt rv-glyf-glimt" size={13} strokeWidth={1.75} />
          <ChevronDown className="rv-hoverChev" size={13} strokeWidth={1.75} />
        </span>
        {slags ? <span className="rv-slags">{slags}</span> : null}
        {sum !== '' && sum != null ? (
          <>
            {slags ? <span className="rv-sep" aria-hidden="true" /> : null}
            {/* Mens raekken koerer foelger teksten ENDEN — ellers ser man kun
                begyndelsen af en lang tanke, og raekken virker doed. */}
            <span className="rv-sum" {...(koerer ? { 'data-foelg-ende': '' } : {})}>
              <span className={`rv-sumT${koerer ? ' shimmer' : ''}`}>{sum}</span>
            </span>
          </>
        ) : <span className="rv-sum" />}
        {mrkat && <span className="rv-mrkat">{mrkat}</span>}
        {foldbar && <span className="rv-chev" aria-hidden="true"><FoldPil aaben={aaben} /><FoldPil aaben={aaben} className="rv-ikon-glimt" /></span>}
      </div>
      {foldbar && aaben && <div className="rv-krop">{krop}</div>}
    </div>
  )
}

function Element({ e, streaming, hale, config, beskedId }: {
  e: ArbejdsElement; streaming: boolean; hale?: boolean; config?: ApiConfig; beskedId?: string
}) {
  if (e.slags === 'mellemsvar') {
    // Jarvis' korte narration MELLEM kaldene. Den bor i gruppen og folder sig
    // sammen med arbejdet — den er ikke en besked (Bjoern 22/9-2026).
    return <Syntese tekst={e.tekst} streaming={streaming} hale={hale} blokId={e.noegle} />
  }
  if (e.slags === 'spor') {
    // ÉN linje der opdaterer sig — den viser det SENESTE trin, og hele
    // forloebet ligger i kroppen. Ni «Koerer kommando: python» under
    // hinanden er stoej; det ene man vil vide er hvor den er naaet til.
    const sidste = e.trin[e.trin.length - 1]!
    // Hvert trin viser vaerktoejets IKON og emnet — ikke serverens label-tekst
    // («Koerer kommando: git status») raat. Bjoern 23/9-2026: «Koerer kommando
    // skal helt vaek og erstattes af ikone og dette echo === burde vise den
    // faktisk kommando». `tool`/`hint` kom med 23/9; en gemt besked fra foer
    // dem har dem ikke, og falder tilbage til `message`.
    const emne = (t: (typeof e.trin)[number]) => t.hint || t.message
    return (
      <Raekke
        Ikon={lookupTool(sidste.tool ?? '').Icon}
        sum={emne(sidste)}
        koerer={streaming && sidste.status === 'running'} fejl={sidste.status === 'error'}
        krop={
          <div className="rv-kort rv-liste rv-sporListe">
            {e.trin.map((t, i) => {
              const TrinIkon = lookupTool(t.tool ?? '').Icon
              return (
                <div key={i} className="rv-i">
                  <TrinIkon className="rv-iIkon" size={13} strokeWidth={1.75} aria-hidden="true" />
                  <span>{emne(t)}</span>
                </div>
              )
            })}
          </div>
        }
      />
    )
  }
  const b = e.blok
  if (b.type === 'thinking') return null
  if (b.type === 'skill_surface') {
    return <BlocksRenderer blocks={[b]} density="compact" streaming={streaming} config={config} />
  }
  if (b.type === 'tool_use') {
    if (SKILL_VAERKTOEJER.has(b.name)) {
      return <BlocksRenderer blocks={[b]} density="compact" streaming={streaming} config={config} />
    }
    const { etiket, familie } = postFor(b.name)
    if (familie === 'terminal' || b.name === 'run_code' || b.name === 'operator_run_code' || b.ptcChildren?.length) {
      return <TerminalKald b={b} streaming={streaming} />
    }
    const meta = lookupTool(b.name)
    const fejl = b.status === 'error'
    // `input` er TOMT mens argumenterne stroemmer ind — de ligger i
    // `partialJson` imens (toolRound.ts:142). Bruger man kun registrets
    // `summarize`, staar raekken tom netop mens den er mest interessant, og
    // fyldes foerst naar hele svaret er faerdigt (Bjoern 23/9-2026).
    // `subjectFromInput` er bobblevisningens egen loesning paa praecis det.
    const emne = subjectFromInput(b.input, b.partialJson) || meta.summarize(b.input, b.result)
    // `+N −M` paa redigerende vaerktoejer. Serverens maalte tal foerst, ellers
    // regnet ud af kaldets argumenter — samme raekkefoelge som bobblevisningen
    // (toolRound.ts:402). Uden den stod `.rv-diffstat` som en DOED klasse:
    // stilen fandtes, men ingen tegnede den (Bjoern 23/9-2026).
    const ds = diffFraResultat(b.result) ?? diffStat(b.name, b.input)
    const sum = ds ? <>{emne} <DiffStat add={ds.add} del={ds.del} /></> : emne
    return (
      <Raekke
        Ikon={meta.Icon} slags={etiket} sum={sum}
        koerer={streaming && b.status === 'running'}
        fejl={fejl}
        krop={kropFor(b.name, b.input, b.result, fejl, config,
          {
            partialJson: b.partialJson,
            running: streaming && b.result == null && (b.status ?? 'running') === 'running',
            output: b.liveOutput,
            truncated: b.liveOutputTruncated,
          },
          { beskedId, toolUseId: b.id })}
        kind={postFor(b.name).familie}
        mrkat={erUnderagent(b.name) ? 'subagent' : undefined}
      />
    )
  }
  // Alt andet — `image`, `file`, `tool_use_summary` og hvad der maatte komme
  // til — gaar gennem bobblevisningens renderer. En `return null` her ville
  // lade blokke forsvinde SPORLOEST: ingen fejl, ingen tom raekke, bare
  // indhold der ikke er der. Det er praecis hvad der skete for `progress`.
  return <BlocksRenderer blocks={[b]} density="compact" streaming={streaming} bevarBlokke />
}

/** Arbejdsrundernes skjulte kroppe bliver stående i DOM'en. Under streaming
 *  kommer der nye blok-arrays ved hvert delta, men færdige blok-objekter er
 *  stabile. Spring deres dyre kort-render over, når indholdet er det samme. */
function sammeArbejdsElementer(a: ArbejdsElement[], b: ArbejdsElement[]): boolean {
  if (a.length !== b.length) return false
  for (let i = 0; i < a.length; i++) {
    const x = a[i]!
    const y = b[i]!
    if (x.slags !== y.slags) return false
    if (x.slags === 'blok' && y.slags === 'blok' && x.blok !== y.blok) return false
    if (x.slags === 'mellemsvar' && y.slags === 'mellemsvar' && x.tekst !== y.tekst) return false
    if (x.slags === 'spor' && y.slags === 'spor'
      && (x.trin.length !== y.trin.length || x.trin.some((t, j) => t !== y.trin[j]))) return false
  }
  return true
}

const Arbejdsdetaljer = memo(function Arbejdsdetaljer({ elementer, aaben, streaming, hale, config, beskedId, meta, ptcUdfald }: {
  meta: string
  ptcUdfald: boolean
  elementer: ArbejdsElement[]
  aaben: boolean
  streaming: boolean
  hale?: boolean
  config?: ApiConfig
  beskedId?: string
}) {
  const key = blockKeys()
  return (
    <div className="rv-arbejdsdetaljer" hidden={!aaben}>
      {!meta && aaben && elementer.every(e => e.slags === 'blok' && e.blok.type === 'thinking')
        && <span className="rv-arbejdsmeta">Ingen synlige værktøjskald</span>}
      {meta && <span className="rv-arbejdsmeta" data-ptc-udfald={ptcUdfald || undefined}>{meta}</span>}
      {elementer.map((e, i) => <Element key={e.slags === 'blok'
        ? (e.blok.type === 'tool_use' ? key('tool', e.blok.id, e.blok.roundKey) : ('blokId' in e.blok && e.blok.blokId) || e.noegle || i)
        : i} e={e} streaming={streaming} hale={hale} config={config} beskedId={beskedId} />)}
    </div>
  )
}, (a, b) => a.meta === b.meta && a.ptcUdfald === b.ptcUdfald
  && a.aaben === b.aaben && a.streaming === b.streaming && a.hale === b.hale
  && a.config === b.config && a.beskedId === b.beskedId
  && sammeArbejdsElementer(a.elementer, b.elementer))

/** Et trin i rundens arbejdsliste. Glyffen er STATUS, ikke dekoration: et
 *  hak betyder «kaldet svarede», et kryds «det fejlede», den skrå streg
 *  «det fik aldrig et svar». Den kørende række beholder rundens egen ring
 *  som aktivitetseffekt — spinneren her er samme `.spin` som resten af huset
 *  bruger, så der ikke kommer en ny animation ind i sproget. */

function ArbejdsrundeImpl({
  visBash, elementer, streaming, hale, sidste, config, etiket, beskedId, turSekunder, workingStep, paceRateRef, udenIndgang: udenIndgangProp = false,
}: {
  /** Afløser den ventende linje: står på samme plads med samme udseende, så den skal ikke glide ind igen. */
  udenIndgang?: boolean
  visBash?: boolean
  workingStep?: string | null
  paceRateRef?: { current: number }
  elementer: ArbejdsElement[]
  streaming: boolean
  hale?: boolean
  sidste: boolean
  config?: ApiConfig
  beskedId?: string
  etiket?: string
  turSekunder?: number | null
}) {
  const [aaben, setAaben] = useState(false)
  // Klæbende: at fjerne mærket senere ville genstarte indgangsanimationen.
  const [udenIndgang] = useState(udenIndgangProp)
  const foldRef = useRef<HTMLButtonElement>(null)
  const huskFold = useFoldPosition(foldRef, aaben)
  const vaerktoejer: Extract<ContentBlock, { type: 'tool_use' }>[] = []
  for (const e of elementer) {
    if (e.slags === 'blok' && e.blok.type === 'tool_use') vaerktoejer.push(e.blok)
  }
  const seneste = vaerktoejer[vaerktoejer.length - 1]
  const diff = summerDiff(vaerktoejer)
  const koerer = Boolean(seneste && streaming && (seneste.status ?? 'running') === 'running')
  // The shared projection selects the active line at the visible frontier.
  // Retain its settled state through the existing visual transition.
  const [overdraget, setOverdraget] = useState(false)
  const aktivSidste = streaming && sidste
  // En sen fejl kan først vises efter overdragelsen. Historik åbnes uden indtoning.
  const [startetLive] = useState(aktivSidste)
  const alleKaldFaerdige = vaerktoejer.length > 0 && vaerktoejer.every(tool => tool.roundComplete)
  const mekaniskAktiv = aktivSidste && !alleKaldFaerdige
  const [synteseStartet, setSynteseStartet] = useState(() => !sidste || !streaming)
  useLayoutEffect(() => {
    if (aktivSidste && synteseStartet) {
      setSynteseStartet(false)
      setOverdraget(false)
    } else if (!synteseStartet && !aktivSidste) setSynteseStartet(true)
  }, [synteseStartet, aktivSidste])
  const codeClosing = synteseStartet
  const codePresence = useCodeCollapsePresence(!codeClosing, true)
  const frozenSeconds = useRef(turSekunder)
  // Den aktive linjes titel er det SENESTE working step (eller kaldets nutid) og står fast til næste kommer — også mens modellen tænker imellem (Bjørn 2/12-2026).
  const staaendeTitel = useRef('')
  // Uret følger linjen så længe den er AKTIV på skærmen — også mens modellen tænker mellem working steps (kaldene er da mekanisk færdige, men
  // linjen er stadig aktiv). Det fryser først ved overdragelsen (`codeClosing`). Chat-laget bevarer den oprindelige regel.
  if (!codeClosing && aktivSidste) frozenSeconds.current = turSekunder
  useLayoutEffect(() => {
    // Kun ÉN vej til `settled`: fadets afslutning — og aldrig tilbage.
    if (codeClosing && !codePresence.present) setOverdraget(true)
  }, [codeClosing, codePresence.present])
  // RUNTIME EJER RUNDE-GRAENSEN (28/11-2026). `overdraget` er den VISUELLE
// overdragelse — fadets afslutning. `roundComplete` er runtime-beviset for at
// alle kallene i runden er afsluttet. De svarer paa to forskellige spoergsmaal,
// og en runde der er mekanisk faerdig maa ikke staa som aktiv mens den venter
// paa et fade. Derfor kraeves begge.
// KUN DEN AKTUELLE POSITION ER AKTIV (6/12-2026). Her stod `!codeClosing` alene,
// saa enhver linje der ikke selv kunne lukke meldte sig som aktiv. Det ramte
// sekvensen kald -> kort tekst -> taenkning: teksten er tagget med rundens EGET
// `roundKey`, saa `efterfoelgerSynlig` springer den over som rundens egen blok,
// og taenkeblokken springes over med vilje — den forrige linje fik derfor aldrig
// sin overdragelse og stod som «venter» med ikon og ur oveni den nye linje.
// Maalt 6/12-2026: 2 runder, BEGGE `data-aktiv-runde`, begge `data-round-state=active`.
// `sidste` er allerede «er jeg den aktuelle position» (sat af `aktivRundeIndex`),
// saa den er den rigtige gate — samme regel som chat-laget altid har haft.
const aktivRunde = aktivSidste && !codeClosing
  const mekanisk = summarizeRound(vaerktoejer)
  // Under udførelse: Jarvis' `description` eller den aktuelle handling.
  // Bagefter: modelens rundeopsummering, ellers en faktuel afslutning.
  //
  // Bjørn 24/9-2026: «det er bare <færdig> der ikk passer ind». Linjen bar før
  // et «Færdig · »-præfiks foran den mekaniske tekst, sat ind for at skelne en
  // afsluttet runde fra en kørende. Ordet var et fremmedelement i en linje der
  // ellers er ren handling — og skelnen findes allerede i shimmeren.
  //
  // Levende kilde (side-2974014f15): serverens `working_step`, når den er
  // meningsfuld — samme vagt som chat mode, så `operator_bash` ikke blinker
  // frem. `workingStep` er global (nyeste), men kun den aktive runde får den
  // (`sidste`), og kun mens dens seneste kald kører.
  //
  // ── Den levende beskrivelse hører til RUNDEN, ikke til det seneste kald ──
  //
  // `koerer` er kun sand mens det seneste kald står `running`. Beskrivelsen
  // faldt derfor til datid (`etiket || mekanisk`) i vinduet mellem mekanisk
  // afslutning og syntese — præcis det vindue hvor modellen tænker på næste
  // runde. Bjørn 1/12-2026: «Når runden afventer sin syntese, må beskrivelsen
  // ikke falde tilbage til datid før den visuelle overdragelse.»
  //
  // I code mode er `aktivRunde` sand indtil den visuelle overdragelse
  // (`!codeClosing`), så den er den rigtige gate. Chat-laget beholder
  // `koerer`, så dets adfærd er uændret.
  const beskrivelseAktiv = aktivRunde
  // Shimmeren på compositoren kræver glid-varianten (den ejer tekstbæreren der får lyskopien); de to andre varianter beholder den gamle `.shimmer`.
  const gpuShimmer = aktivRunde && laesTitelVariant() === 'glid'
  const levendeStep = beskrivelseAktiv && sidste ? (workingStep ?? '').replace(/\s+/g, ' ').trim() : ''
  // Titlen i den AKTIVE linje er kun working steps (2/12-2026). «Tænker» var en tilstand der skiftede med hvert step og dominerede den levende følelse
  // (Bjørn: «tænker ud af den aktive rundelinje … den må blive stående på det sidste step til næste step sker, selv om den tænker imellem»). Et nyt step
  // (eller et nyt kald i nutid) afløser den; ellers står det seneste. Først når linjen aldrig har haft en titel (turens første tænkning) falder den til «Tænker» (se `TitelCrossfade`).
  const internt = (value: string) => vaerktoejer.some(tool => erInterntVaerktoejsnavn(value, tool.name))
  // The last announced batch can finish before its siblings. A single
  // visual line may span multiple rounds, so only consider this round.
  // A sibling shell script may be announced last while a PTC child is active.
  const siblings = beskrivelseAktiv && seneste?.roundKey
    ? vaerktoejer.filter(t => t.roundKey === seneste.roundKey && t.name === 'run_code'
      && t.status === 'running' && !t.roundComplete) : []
  const active = siblings.findLast(t => t.ptcChildren?.some(c => c.status === 'running'))
  const childStep = active?.ptcChildren?.findLast(c => c.status === 'running')?.detail
  const batch = koerer ? seneste : siblings.at(-1)
  const batchDescription = batch && ['run_code', 'operator_run_code'].includes(batch.name)
    ? toolDescription(batch.name, batch.input, batch.partialJson) : ''
  // Et generisk underkald som »Kører kommando« skal ikke skjule scriptets handling.
  const childAction = childStep && isMeaningfulStatus(childStep) && !internt(childStep) ? childStep : ''
  const beskrivKald = childAction || batchDescription || (levendeStep && isMeaningfulStatus(levendeStep) && !internt(levendeStep) ? levendeStep
    : koerer && seneste ? describeTool(seneste.name, seneste.input, true, seneste.partialJson, seneste.result, seneste.status, seneste.effectClass) : '')
  const direkte = seneste?.name === 'bash' || seneste?.name === 'operator_bash'
  const kandidat = direkte ? visKommando(beskrivKald) : beskrivKald
  if (beskrivelseAktiv && kandidat) staaendeTitel.current = kandidat
  // En linje der præsenteres aktivt mens runtime allerede er videre (kaldet er færdigt, intet step er kommet) og aldrig har haft en titel, fortæller stadig hvad den
  // præsenterer: kaldets egen beskrivelse i nutid — ikke «Tænker». Et tidligere step står fast og vinder over denne reserve.
  const egenBeskrivelse = seneste ? describeTool(seneste.name, seneste.input, true, seneste.partialJson, seneste.result, seneste.status) : ''
  const tankeSekunder = elementer.flatMap(e => e.slags === 'blok' && e.blok.type === 'thinking'
    && typeof e.blok.seconds === 'number' ? [e.blok.seconds] : []).reduce((a, b) => a + b, 0)
  // En konkret beskrivelse fra et enkelt script overlever genindlæsning.
  // Ved flere scripts må ét af dem ikke komme til at beskrive hele runden.
  const handling = !beskrivelseAktiv && vaerktoejer.length === 1 && seneste
    ? toolDescription(seneste.name, seneste.input, seneste.partialJson) : ''
  const rundetekst = beskrivelseAktiv
    ? (kandidat || staaendeTitel.current || egenBeskrivelse)
    // En forladt linje bærer modellens etiket for strækningen (Jarvis' egen linje eller den lokale qwen, dømt af serverens værn), og først når den ikke
    // er landet endnu, den mekaniske. 2/12-2026: 0.6.474 lod den mekaniske overtage helt; Bjørn: «beskrivelsen for den efterladte runde skal ikke være
    // mekanisk». `etiketFor` tager den SENESTE rundes etiket i strækningen, og den foregående hvis den endnu ikke er landet.
    : (etiket && !internt(etiket) ? etiket : (handling && !internt(handling) ? handling : mekanisk) || (!vaerktoejer.length && tankeSekunder >= 1 ? `Tænkte i ${formatTid(tankeSekunder)}` : ''))
  const beskrivelse = direkte ? visKommando(rundetekst) : rundetekst
  // ── Arbejdstrinnene (Bjørn 15/11-2026) ──────────────────────────────────
  // Den AKTIVE runde viser processen, den AFSLUTTEDE viser resultatet.
  // Trinnene udledes af rundens egne `tool_use`-blokke (`lib/rundeTrin.ts`),
  // så et trin kun kan stå der hvis serveren faktisk sendte kaldet.
  const trin = arbejdsTrin(elementer, mekaniskAktiv)
  const [plads, setPlads] = useState(36)
  useLayoutEffect(() => {
    const knap = foldRef.current
    if (!visBash || !aktivRunde || !knap || typeof ResizeObserver === 'undefined') return
    const resize = new ResizeObserver(([entry]) => {
      if (entry && entry.contentRect.width > 0) setPlads(Math.max(16, Math.floor((entry.contentRect.width - 132) / 8)))
    })
    resize.observe(knap)
    return () => resize.disconnect()
  }, [visBash, aktivRunde])
  const bash = useBashTitel(vaerktoejer, !!visBash && aktivRunde, plads, batchDescription || levendeStep)
  // ── LISTEN UNDER DEN AKTIVE LINJE ER FJERNET (1/12-2026) ────────────────
  //
  // Bjørn: «Den voksende liste af aktiveTrin fjernes fra den automatiske
  // aktive præsentation. Alle arbejdstrin bevares og er fortsat tilgængelige
  // ved udfoldning.» Linjen bærer selv den levende beskrivelse gennem
  // `TitelCrossfade`; en voksende liste under den konkurrerede med den om
  // opmærksomheden og gentog hvad linjen allerede sagde. Trinnene ligger
  // uændret i folden (`Arbejdsdetaljer`), som er stedet man læser historikken
  // — og `trin` bruges stadig til den ærlige meta om fejl og kald uden svar.
  // Afviklingen: linjen er ikke aktiv længere, men den er heller ikke efterladt
  // endnu. Metalinjen og fejlfarven hører til den EFTERLADTE linje og må ikke
  // dukke op midt i fadet og ændre højden mens det løber.
  const roligOvergang = codeClosing && !overdraget
  // Lad titlen pace uafhængigt af tallet, som fader ind med uret.
  const visUdfald = !aktivRunde && !roligOvergang
  const meta = trinMeta(trin, visUdfald)
  const ptcUdfald = visUdfald && trin.some(t => t.parentId !== undefined)
  return (
    <div ref={codePresence.ref} className="rv-arbejdsrunde"
      {...({ 'data-code-round': '', 'data-round-id': roundLineKey(elementer),
        // Kun den AKTUELLE linje maa melde 'active'/'settling'. En tidligere linje
        // i samme tur er historik, ogsaa naar dens efterfoelger er en taenkeblok
        // der (med vilje) ikke lukker den — se `aktivRunde` ovenfor.
        'data-round-state': !sidste ? 'settled' : codeClosing ? (overdraget ? 'settled' : 'settling') : 'active',
        'data-mechanical-complete': alleKaldFaerdige ? 'true' : 'false',
      })}
      // Code Mode: synligheden ejes af `data-round-state` (livscyklussen), ikke
      // af pacerens skjul-signal — se `RaekkeTranskript.test.tsx`, «lader
      // rundens livscyklus være uafhængig af pacerens skjul-signal».
      {...(aktivRunde ? { 'data-aktiv-runde': '' } : {})}
      {...(startetLive ? { 'data-startet-live': '' } : {})}
      {...(udenIndgang ? { 'data-uden-indgang': '' } : {})}
      {...(visUdfald && trin.some((t) => t.status === 'failed') ? { 'data-fejl': '' } : {})}
      >
      <button type="button" ref={foldRef} className="rv-arbejdsknap" aria-expanded={aaben}
        {...(aktivRunde ? { 'data-koerer': '' } : {})}
        onClick={() => { huskFold(); setAaben((v) => !v) }}>
        {/* Kun den AKTIVE runde bærer et ikon (Bjørn 15/11-2026: «fjern
            iconerne foran de færdige rundelinjer men ikk den aktive»).
            Den færdige runde er ren tekst — dens form er allerede fortalt i
            ordene, og et værktøjsikon foran hver afsluttet linje gjorde
            kolonnen urolig uden at tilføje noget man kunne handle på. */}
        {/* Ikonet BLIVER monteret gennem afviklingen (`!overdraget`), men det
            spinner ikke: en afviklende linje må ikke se aktiv ud, og en
            afmontering ville ændre højden midt i fadet. */}
        {!overdraget && (
          <span className="rv-arbejdsikon" aria-hidden="true">
            <JarvisRing size={15} spinning={aktivRunde} tone="working" />
          </span>
        )}
        <span className={`rv-arbejdsindhold${aktivRunde ? (gpuShimmer ? ' shimmer shimmer-gpu' : ' shimmer') : ''}`}>
          <TitelCrossfade efterTitel={bash?.videre} tekst={bash?.tekst || beskrivelse || (aktivRunde ? 'Tænker' : 'Tænkte')} aktiv={aktivRunde} pace={aktivRunde} paceRateRef={paceRateRef} variant={laesTitelVariant()} shimmer={gpuShimmer} className={bash?.kommando ? 'rv-arbejdsfortaelling rv-live-kommando' : 'rv-arbejdsfortaelling'} />
          {diff && <DiffStat add={diff.add} del={diff.del} />}
          {!overdraget && typeof frozenSeconds.current === 'number'
            ? <span className="rv-rundeur"><RullendeUr sek={frozenSeconds.current!} /></span>
            : null}
        </span>
        <span className="rv-turC" aria-hidden="true"><FoldPil aaben={aaben} /><span className="rv-glimt-vindue"><FoldPil aaben={aaben} className="rv-ikon-glimt" /></span></span>
      </button>
      {/* Niveau 1-listen er fjernet 1/12-2026 — se kommentaren ved `trin`.
          Linjen bærer selv den levende beskrivelse; trinnene ligger uændret i
          folden (`Arbejdsdetaljer`), som er stedet man læser historikken. */}
      <Arbejdsdetaljer meta={meta} ptcUdfald={ptcUdfald} elementer={elementer} aaben={aaben} streaming={streaming} hale={hale} config={config} beskedId={beskedId} />
    </div>
  )
}

const Arbejdsrunde = memo(ArbejdsrundeImpl, (a, b) =>
  a.visBash === b.visBash && a.streaming === b.streaming && a.hale === b.hale && a.sidste === b.sidste
  && a.turSekunder === b.turSekunder
  && a.workingStep === b.workingStep && a.udenIndgang === b.udenIndgang
  && a.paceRateRef === b.paceRateRef
  && a.config === b.config && a.beskedId === b.beskedId && a.etiket === b.etiket
  && sammeArbejdsElementer(a.elementer, b.elementer))

/** Shared round-line view inside a turn's work fold. */
export function Arbejdsforloeb({ visBash, blocks, streaming, hale = streaming, config, beskedId, annotations, rundeEtiketter, tankeResumeer, aktivLinje = true, aktivRundeKey, workingStep, turSekunder, visHeleSynteser = false, ventLinje = false, paceRateRef }: {
  /** Må en ventende aktiv linje stå efter en afsluttet syntese, mens modellen skriver næste kald? */
  visBash?: boolean
  ventLinje?: boolean
  blocks: ContentBlock[]; streaming: boolean; hale?: boolean; config?: ApiConfig; beskedId?: string
  visHeleSynteser?: boolean
  annotations?: ReturnType<typeof turnAnnotations>
  rundeEtiketter?: Record<string, string>
  tankeResumeer?: Record<string, string>
  /** Ejer denne visning den aktive rundelinje?
   *
   *  Chat mode har SIN EGEN rundelinje under turhovedet (`chat-flow-round`,
   *  `ChatFlowPresentation.tsx`). Naar den staar, er foldens sidste runde
   *  HISTORIK — men den meldte sig ogsaa som aktiv, og saa stod der to linjer
   *  med hver sin titel: den ydre med working steppet, foldens med «Tænker»
   *  (den faar ikke steppet, fordi den ikke kender runden). Det er den
   *  dobbelthed Bjørn saa 4/12-2026. Reglen er derfor: praecis ÉN visning
   *  ejer aktiviteten, og kalderen afgoer hvilken. */
  aktivLinje?: boolean
  aktivRundeKey?: string | null
  /** Working steppet hoerer til den linje der ER aktiv — ogsaa naar den ligger
   *  her og ikke i den ydre linje. */
  workingStep?: string | null
  paceRateRef?: { current: number }
  turSekunder?: number | null
}) {
  const {labels, thoughts} = annotations ?? turnAnnotations(blocks, rundeEtiketter, tankeResumeer)
  const usedThoughts = new Set<string>()
  // Saved turns also include a flat progress echo per wrapper. Collapse only
  // an exact terminal match, preserving child, orphan and conflicting records.
  const settled = new Map<string, string>()
  if (!streaming) for (const b of blocks) {
    if (b.type === 'tool_use' && b.id && !b.anomali && (b.status === 'done' || b.status === 'error')
      && ['run_code', 'operator_run_code', 'bash', 'operator_bash'].includes(b.name)) settled.set(b.id, b.status)
  }
  const work = blocks.flatMap((b): ContentBlock[] => {
    if (b.type === 'tool_use_summary') return []
    if (b.type === 'progress' && b.parent_tool_use_id === null && settled.get(b.tool_use_id) === b.status) return []
    if (b.type === 'text') return [{ ...b, phase: 'commentary', code_answer_protocol: 1, code_answer_start: false }]
    const thought = b.type === 'tool_use' ? annotationFor(thoughts, b) : undefined
    if (!thought || b.type !== 'tool_use') return [b]
    const identity = JSON.stringify([b.roundKey, thought])
    if (usedThoughts.has(identity)) return [b]
    usedThoughts.add(identity)
    return [{ type: 'thinking', thinking: thought, roundKey: b.roundKey }, b]
  })
  // The shared round projection determines the work lines for both modes.
  const sections = opdel(work, true, !streaming).workLines
  // A round can retain its original slot while additional work with the same
  // runtime identity arrives after a synthesis. Use the shared projection's
  // active identity, with the last work line as legacy/no-key fallback.
  const aktivSektion = sections.findLastIndex(section => section.slags === 'runde'
    && section.elementer.some(e => e.slags === 'blok' && (e.blok.type === 'thinking' || e.blok.type === 'tool_use')
      && !!e.blok.roundKey && e.blok.roundKey === aktivRundeKey))
  const sidsteRunde = sections.findLastIndex(section => section.slags === 'runde')
  // DEN VENTENDE AKTIVE LINJE (22/12-2026, Bjørn: «når han skriver en fil som det første i runden … først vist
  // når filskrivningen er sket»). Runtimen kender et kald først når modellen har skrevet HELE argumentet — for
  // en filskrivning er det flere sekunder (`write_file` median 10 s mod 4,7 s for `bash`), og Ollama sender
  // kaldet som ét objekt, så der findes intet tidligt signal. Står den sidste syntese stille, og er der ingen
  // runde efter den, viser vi derfor en generisk aktiv linje («Tænker») indtil den rigtige runde afløser den.
  const haleSektion = sections[sections.length - 1]
  const haleSyntese = haleSektion?.slags === 'syntese' ? haleSektion.tekst : ''
  const stilleSyntese = useStilleTekst(haleSyntese, VENT_LINJE_STILLE_MS)
  const visVenter = ventLinje && streaming && haleSyntese.trim().length > 0 && stilleSyntese
  const venterSidst = useRef(false)
  const afloeserVenter = venterSidst.current && !visVenter
  useEffect(() => { venterSidst.current = visVenter }, [visVenter])
  return <>{sections.map((section, index) => {
    if (section.slags === 'syntese') return <Syntese key={section.noegle ?? `s${index}`} tekst={section.tekst} visHeleSynteser={visHeleSynteser} streaming={streaming} hale={hale} blokId={section.noegle} ackTurn={section.ackTurn} streamIndex={section.streamIndex} ackLead={section.ackLead} />
    if (section.slags === 'enkelt') return <Element key={`e${index}`} e={section.element}
      streaming={streaming} hale={hale} config={config} beskedId={beskedId} />
    const erAktiv = aktivLinje && index === (aktivSektion >= 0 ? aktivSektion : sidsteRunde)
    return <Arbejdsrunde visBash={visBash} key={roundLineKey(section.elementer) ?? index}
      elementer={section.elementer} streaming={streaming} hale={hale} sidste={erAktiv}
      turSekunder={erAktiv ? turSekunder : undefined}
      workingStep={erAktiv ? workingStep : undefined}
      paceRateRef={erAktiv ? paceRateRef : undefined}
      udenIndgang={erAktiv && afloeserVenter}
      config={config} beskedId={beskedId} etiket={etiketFor(section.elementer, labels, !erAktiv || !streaming)} />
  })}
  {visVenter ? <Arbejdsrunde key="venter" elementer={VENTENDE_ELEMENTER} streaming={streaming} hale={hale} sidste
    turSekunder={turSekunder} paceRateRef={paceRateRef} config={config} beskedId={beskedId} /> : null}</>
}

/** Den ventende linje er en tom tænke-blok: samme visning som turens første «Tænker». */
const VENTENDE_ELEMENTER: ArbejdsElement[] = [{ slags: 'blok', blok: { type: 'thinking', thinking: '' } }]
/** Hvor længe den sidste syntese skal stå uændret, før modellen anses for at være færdig med den. */
const VENT_LINJE_STILLE_MS = 600

/** Er `tekst` uændret i `ms`? Tom tekst er aldrig stille. */
function useStilleTekst(tekst: string, ms: number): boolean {
  const [stille, setStille] = useState(false)
  useEffect(() => {
    setStille(false)
    if (!tekst) return undefined
    const t = window.setTimeout(() => setStille(true), ms)
    return () => window.clearTimeout(t)
  }, [tekst, ms])
  return stille
}

function etiketFor(elementer: ArbejdsElement[], etiketter: Record<string, string>, afsluttet: boolean): string | undefined {
  if (afsluttet) {
    const samlet = samletTitel(elementer.flatMap(e =>
      e.slags === 'blok' && e.blok.type === 'tool_use' ? [e.blok] : []), etiketter)
    if (samlet) return samlet
  }
  for (let i = elementer.length - 1; i >= 0; i--) {
    const e = elementer[i]
    if (e?.slags === 'blok' && e.blok.type === 'tool_use') {
      const label = annotationFor(etiketter, e.blok)
      if (label) return label
    }
  }
  return undefined
}
