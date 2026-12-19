/**
 * Rækkevisningen: synteser med foldbare arbejdsrunder imellem.
 *
 * ## Hvad den er
 *
 * Et alternativ til bobblevisningen, bag en knap. Turens eksisterende
 * Working-linje rummer synlige synteser og en foldbar række for hvert stykke
 * værktøjsarbejde imellem dem. Det endelige svar bliver stående.
 *
 * ## Hvorfor den føles glat
 *
 * Det er ikke animation. Det er at intet skifter højde mens svaret streamer:
 * rækken er 24px før, under og efter, og teksten klippes i stedet for at
 * ombryde. `contain: size layout` sidder ÉT sted — på den sammenfoldede
 * tænke-række — præcis som i forlægget.
 *
 * ## Hvad den IKKE rører
 *
 * Composer og save-rail ligger udenfor. Den tidligere separate liveness-linje
 * er siden samlet ind i den aktive arbejdsrunde.
 * Prosaen går stadig gennem `BlocksRenderer`, så markdown, kodeblokke og
 * billeder er nøjagtig som i bobblevisningen.
 */
import { memo, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Sparkles, Sparkle, ChevronDown, type LucideIcon } from 'lucide-react'
import { FoldPil, TitelCrossfade, TurHoved } from './TurHoved'
import type { ContentBlock } from '../../lib/sseProtocol'
import type { ApiConfig } from '../../lib/api'
import { codeAnswerStarted, answerPresentationReady } from '../../lib/codeTurnPresentation'
import { opdel, opdelArbejdsrunder, turFortalt, type ArbejdsElement } from '../../lib/raekkeModel'
import { laesTitelVariant } from '../../lib/titelVariant'
import { efterfoelgerSynlig, rundeTilstande, samlRunder, type RundeTilstand } from '../../lib/rundeModel'
import { lookupTool } from '../../lib/toolRegistry'
import { describeTool, subjectFromInput, summarizeRound, summerDiff } from '../../lib/toolRound'
import { arbejdsTrin, trinMeta } from '../../lib/rundeTrin'
import { isMeaningfulStatus } from '../../lib/chatFlowModel'
import { diffFraResultat, diffStat } from '../../lib/diffStat'
import { postFor, kropFor } from './raekkeKroppe'
import { erUnderagent } from '../../lib/agentKald'
import { BlocksRenderer, afslutForladteKald, etiketterFraBlokke, resumeerFraBlokke } from './BlocksRenderer'
import { MarkdownRenderer } from './MarkdownRenderer'
import { useFoldPosition } from './useFoldPosition'
import { useFoldHukommelse } from '../../lib/foldHukommelse'
import { BilledArbejdeAnimation, levendeBilledArbejde } from './ImageGeneration'
import { JarvisRing } from '../shell/JarvisRing'
import { RullendeCifre, RullendeTokens, RullendeUr } from '../feedback/RullendeTal'
import { terminalContentVisible } from '../../lib/terminalDelivery'
import { useCodeCollapsePresence } from './useCodeCollapsePresence'

/** Første linje af en tanke — resten ligger i kroppen. */
function foersteLinje(s: string): string {
  const t = s.trim().split('\n').find((l) => l.trim()) ?? ''
  return t.trim()
}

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

const Syntese = memo(function Syntese({ tekst, streaming, hale, blokId }: {
  tekst: string; streaming: boolean; hale?: boolean
  /** Sektionens eksisterende blok-identitet fra `raekkeModel.noegle` — se
   *  `MarkdownRenderer.blokId`. Uden den deler alle synteser nøglen «md». */
  blokId?: string
}) {
  return <div className="rv-mellem"><MarkdownRenderer text={tekst} streaming={streaming} hale={hale} bevarBlokke blokId={blokId} /></div>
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
  if (b.type === 'thinking') {
    return (
      <Raekke
        tanke Ikon={Sparkles} slags="Think"
        sum={foersteLinje(b.thinking)}
        koerer={streaming && !b.seconds}
        krop={<div className="rv-kort"><pre>{b.thinking}</pre></div>}
      />
    )
  }
  if (b.type === 'skill_surface') {
    return <Raekke Ikon={Sparkle} slags="Skill" sum={b.matches.map((m) => m.name).join(' · ')} />
  }
  if (b.type === 'tool_use') {
    const { etiket } = postFor(b.name)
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
        Ikon={meta.Icon} slags={etiket}
        sum={sum}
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

const Arbejdsdetaljer = memo(function Arbejdsdetaljer({ elementer, aaben, streaming, hale, config, beskedId, codeLook = false }: {
  elementer: ArbejdsElement[]
  aaben: boolean
  codeLook?: boolean
  streaming: boolean
  hale?: boolean
  config?: ApiConfig
  beskedId?: string
}) {
  return (
    <div className="rv-arbejdsdetaljer" hidden={!aaben}>
      {elementer.map((e, i) => <Element key={codeLook && e.slags === 'blok'
        ? (e.blok.type === 'tool_use' ? e.blok.id : ('blokId' in e.blok && e.blok.blokId) || e.noegle || i)
        : i} e={e} streaming={streaming} hale={hale} config={config} beskedId={beskedId} />)}
    </div>
  )
}, (a, b) => a.aaben === b.aaben && a.streaming === b.streaming && a.hale === b.hale
  && a.config === b.config && a.beskedId === b.beskedId && a.codeLook === b.codeLook
  && sammeArbejdsElementer(a.elementer, b.elementer))

/** Et trin i rundens arbejdsliste. Glyffen er STATUS, ikke dekoration: et
 *  hak betyder «kaldet svarede», et kryds «det fejlede», den skrå streg
 *  «det fik aldrig et svar». Den kørende række beholder rundens egen ring
 *  som aktivitetseffekt — spinneren her er samme `.spin` som resten af huset
 *  bruger, så der ikke kommer en ny animation ind i sproget. */

function ArbejdsrundeImpl({
  elementer, streaming, hale, sidste, config, etiket, beskedId, turSekunder, skjult = false, workingStep, codeLifecycle = false, codeLook = codeLifecycle, runtime, efterfoelgerSynlig: efterfoelgerSet = false,
}: {
  workingStep?: string | null
  codeLifecycle?: boolean
  /** RUNDENS UDSEENDE, uafhaengigt af livscyklussen (6/12-2026). Chat mode
   *  uden for hoveds fold skal tegnes som code mode, men maa ikke arve fadet,
   *  det frosne ur eller `synteseStartet` — de hoerer til livscyklussen, som
   *  `codeLifecycle` fortsat ejer alene. Default = `codeLifecycle`, saa
   *  code mode er uaendret. */
  codeLook?: boolean
  /** Rundens tilstand fra den KOMPLETTE blokmodel (`rundeModel`): kendt uanset hvor langt visningen er nået. */
  runtime?: RundeTilstand
  /** Er rundens efterfølger begyndt at blive SET (første synlige tegn / blok i det viste præfiks)? Overdragelsen følger dette, ikke modtagelsen. */
  efterfoelgerSynlig?: boolean
  /** Visningen er færdig: strømmen er slut OG teksten er vist til sidste tegn (`svarRuller` falsk). Netværksstrømmen kan slutte længe før. */
  elementer: ArbejdsElement[]
  streaming: boolean
  hale?: boolean
  sidste: boolean
  config?: ApiConfig
  beskedId?: string
  etiket?: string
  turSekunder?: number | null
  skjult?: boolean
}) {
  const [aaben, setAaben] = useState(false)
  const foldRef = useRef<HTMLButtonElement>(null)
  const huskFold = useFoldPosition(foldRef, aaben)
  const vaerktoejer: Extract<ContentBlock, { type: 'tool_use' }>[] = []
  for (const e of elementer) {
    if (e.slags === 'blok' && e.blok.type === 'tool_use') vaerktoejer.push(e.blok)
  }
  const seneste = vaerktoejer[vaerktoejer.length - 1]
  const diff = summerDiff(vaerktoejer)
  const koerer = Boolean(seneste && streaming && (seneste.status ?? 'running') === 'running')
  // En tænkeblok uden `seconds` er stadig ÅBEN — modellen tænker endnu. Bjørn
  // 1/12-2026: «både resultater og tænkeblokke skal være færdige før den
  // forlader». Rundens visuelle livscyklus skal derfor omfatte tænkningen,
  // ikke kun de færdige tool results. Uden dette ville `round_complete` rive
  // linjen ned mens en tænkeblok i samme runde stadig skrev sig færdig.
  const tankeUndervejs = runtime ? runtime.taenkerUnderVejs : streaming && elementer.some((e) =>
    e.slags === 'blok' && e.blok.type === 'thinking' && e.blok.seconds == null)
  // Et afsluttet kald afslutter ikke nødvendigvis Jarvis' arbejdsrunde. Hold
  // den sidste fortælling levende indtil en ny sektion eller svaret begynder.
  //
  // 3/10-2026 (Bjørn): «i runde linjerne … skal shimmer fortsætte til første
  // tænke i næste runde, ellers opstår der et par sekunders stilhed hvor du
  // tænker». Fejlen var `harSvar`: den tæller ALT efter sidste værktøjskald som
  // «svar» — også rundeopsummeringen (`tool_use_summary`), som lander lige når
  // værktøjet er færdigt. Derfor døde shimmeren i præcis det vindue hvor
  // modellen tænker på næste runde, og rækken stod død i et par sekunder.
  // Puls, det samlede tur-ur og ét fælles shimmerfelt bliver derfor på den
  // sidste aktive runde helt til stream-stop.
  // ── Overdragelsen aktiv → afsluttet sker på fadets AFSLUTNING (27/11-2026) ──
  //
  // `skjult` er pacerens signal om at en syntese nu skriver sig. Den aktive
  // linje fader da ud (`data-pacing-skjult`), men blev stående som en usynlig
  // boks i fuld højde (målt: 84 px) under hele syntesen — et tomrum mellem
  // runden og den syntese der er begyndt — og først når næste runde ankom,
  // sprang den til 38 px og blev synlig igen, så teksten under den rykkede 46 px
  // i én frame. Nu overtager den AFSLUTTEDE linje pladsen når fadet er færdigt
  // (`transitionend`, ikke en timer): samme plads, uden spring, og uden at røre
  // paceren — den læses kun som input (`skjult`), aldrig skrevet til.
  const [overdraget, setOverdraget] = useState(false)
  const aktivSidste = streaming && sidste
  const alleKaldFaerdige = runtime ? vaerktoejer.length > 0 && runtime.mekaniskFaerdig
    : vaerktoejer.length > 0 && vaerktoejer.every((tool) => tool.roundComplete)
  const mekaniskAktiv = aktivSidste && !alleKaldFaerdige
  // ── MEKANISK AFSLUTNING ER IKKE VISUEL OVERDRAGELSE (rettet 30/11-2026) ──
  //
  // `round_complete` fryser uret og er sandheden om at rundens kald er færdige
  // (`data-mechanical-complete`). Den må IKKE alene rive linjen ned.
  //
  // MÅLT 30/11-2026 i den kørende Desk (4.885 samples à 40 ms): linjen gik til
  // `settling` 57 ms efter `round_complete` og var `settled` 453 ms efter —
  // mens syntesen først begyndte at skrive ~2,3 s senere. I det vindue stod der
  // hverken en aktiv linje eller en syntese. Bjørn: «den aktive skal forlade
  // samtidig med syntesen starter eller lige før».
  //
  // Overdragelsen hænger derfor på DENNE rundes syntese. `skjult` er allerede
  // «denne runde er den sidste, og der skrives tekst nu» — et strukturelt
  // signal fra blokkene, ikke et ur. Den LATCHES: når overdragelsen er begyndt,
  // kan et skift i pacerens tilstand ikke kalde linjen tilbage.
  const [synteseStartet, setSynteseStartet] = useState(() => codeLifecycle && (!sidste || !streaming))
  useLayoutEffect(() => {
    if (!codeLifecycle || synteseStartet) return
    // Syntesen for denne runde skriver sig nu — og rundens egne kald er ikke
    // længere i gang. `koerer` er den strukturelle vagt: en linje må ikke
    // forlade mens dens seneste kald stadig står som `running`, uanset hvad
    // kalderen sender af skjul-signal.
    if (skjult && !koerer && !tankeUndervejs) { setSynteseStartet(true); return }
    // Terminale undtagelser, så en linje aldrig bliver hængende: en ny runde har
    // overtaget pladsen, eller turen sluttede uden en syntese (agentic-vejen kan
    // mangle `round_complete`, og så findes der intet at vente på). En ÅBEN
    // tænkeblok får lov at holde linjen levende indtil den lukkes — men turens
    // slutning overstyrer også den, så intet står tilbage som aktivt.
    if (!sidste || !streaming) setSynteseStartet(true)
  }, [codeLifecycle, synteseStartet, skjult, koerer, tankeUndervejs, sidste, streaming])
  // MED runtime-tilstand (`runtime` findes) følger AKTIVITETEN DEN VISUELLE FRONT, ikke runtime (2/12-2026, målt i den rigtige app).
  //
  // En linje er den arbejdsstrækning brugeren AKTUELT præsenteres for: den er aktiv mens turen kører og indtil efterfølgerens første SYNLIGE tegn er set
  // (`efterfoelgerSet`, beregnet af `efterfoelgerSynlig` mod den viste liste). Runtime-tilstanden — kald færdige, tænkning, efterfølger MODTAGET — afgør ikke om
  // linjen er aktiv: runtime er normalt en eller flere runder foran den pacede visning. Før stod her `runtimeAktiv` og en `saaAktiv`-ref («en runde der fødes
  // afsluttet fremkommer afsluttet»): en linje født mens runtime allerede var videre blev aldrig aktiv. Baseline med 7 runder: runde 1-4 aldrig aktive, 29,6 s uden
  // aktiv linje. Det tog MODTAGELSE for SYNLIGHED.
  //
  // Det der stadig holder linjer afsluttede: turen kører ikke (historik), efterfølgerens tegn er synligt (replay, reconnect, en lovlig øjeblikkelig overdragelse).
  const aktivVisuelt = runtime ? streaming && !efterfoelgerSet : false
  const codeClosing = codeLifecycle
    ? (runtime ? !aktivVisuelt : synteseStartet)
    : !mekaniskAktiv
  const codePresence = useCodeCollapsePresence(!codeClosing, true)
  const frozenSeconds = useRef(turSekunder)
  // Den aktive linjes titel er det SENESTE working step (eller kaldets nutid) og står fast til næste kommer — også mens modellen tænker imellem (Bjørn 2/12-2026).
  const staaendeTitel = useRef('')
  // Uret følger linjen så længe den er AKTIV på skærmen — også mens modellen tænker mellem working steps (kaldene er da mekanisk færdige, men
  // linjen er stadig aktiv). Det fryser først ved overdragelsen (`codeClosing`). Chat-laget bevarer den oprindelige regel.
  if (codeLifecycle ? !codeClosing : mekaniskAktiv) frozenSeconds.current = turSekunder
  useLayoutEffect(() => {
    // Kun ÉN vej til `settled`: fadets afslutning — og aldrig tilbage.
    if (codeLifecycle && codeClosing && !codePresence.present) setOverdraget(true)
  }, [codeLifecycle, codeClosing, codePresence.present])
  // Har linjen nogensinde stået synlig som aktiv? Kun da findes der et fade at
  // vente på.
  //
  // RETTET 27/11-2026 (Bjørn: «den aktive rundelinje er væk i code mode????»).
  // Her stod `if (!havdeVaeretSynlig.current || udenAnimation) setOverdraget(true)`.
  // Den gren antog at en runde der monteres MENS pacen skriver, aldrig bliver
  // synlig — men det er kun sandt hvis den aldrig bliver aktiveret. I code mode
  // skrives synteser mellem runderne hele turen, så `skjulAktivRunde` er sand
  // næsten fra første sekund: hver ny runde blev født med `skjult = true`,
  // `havdeVaeretSynlig` var falsk, og `overdraget` blev sat i samme frame.
  // `aktivRunde` faldt dermed til falsk fra første frame — ingen `data-aktiv-runde`,
  // intet ikon, ingen shimmer, intet ur, og trinlisten kollapsede med det samme.
  // Linjen var der ikke.
  //
  // Reglen er nu: en runde der fødes midt i pacing SKAL stå synlig som aktiv.
  // Fadet kommer når syntesen tager over, og `transitionend` bærer overdragelsen.
  // Kun `prefers-reduced-motion` — hvor der ikke findes noget fade at vente på —
  // giver en øjeblikkelig overdragelse.
  const havdeVaeretSynlig = useRef(false)
  // Layout-effekt: den fadede frame må ikke nå at blive malet.
  useLayoutEffect(() => {
    if (codeLifecycle) return
    if (!aktivSidste) { setOverdraget(false); havdeVaeretSynlig.current = false; return }
    if (!skjult) { havdeVaeretSynlig.current = true; return }
    // Uden animation findes der intet fade-slut at vente på.
    const udenAnimation = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (udenAnimation) { setOverdraget(true); return }
    // Linjen er synlig fra sin første malede frame — også når pacen allerede
    // skriver. Uden dette ville den aldrig få et fade at vente på, og
    // `transitionend` ville aldrig komme.
    havdeVaeretSynlig.current = true
  }, [aktivSidste, skjult, codeLifecycle])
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
const aktivRunde = codeLifecycle ? aktivSidste && !codeClosing
  : aktivSidste && !overdraget && !alleKaldFaerdige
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
  const beskrivelseAktiv = codeLifecycle ? aktivRunde : koerer && aktivSidste
  // Shimmeren på compositoren kræver glid-varianten (den ejer tekstbæreren der får lyskopien); de to andre varianter beholder den gamle `.shimmer`.
  const gpuShimmer = codeLifecycle && aktivRunde && laesTitelVariant() === 'glid'
  const levendeStep = beskrivelseAktiv && sidste ? (workingStep ?? '').replace(/\s+/g, ' ').trim() : ''
  // Titlen i den AKTIVE linje er kun working steps (2/12-2026). «Tænker» var en tilstand der skiftede med hvert step og dominerede den levende følelse
  // (Bjørn: «tænker ud af den aktive rundelinje … den må blive stående på det sidste step til næste step sker, selv om den tænker imellem»). Et nyt step
  // (eller et nyt kald i nutid) afløser den; ellers står det seneste. Først når linjen aldrig har haft en titel (turens første tænkning) falder den til «Tænker» (se `TitelCrossfade`).
  const kandidat = levendeStep && isMeaningfulStatus(levendeStep) ? levendeStep
    : koerer && seneste ? describeTool(seneste.name, seneste.input, true, seneste.partialJson, seneste.result, seneste.status) : ''
  if (beskrivelseAktiv && kandidat) staaendeTitel.current = kandidat
  // En linje der præsenteres aktivt mens runtime allerede er videre (kaldet er færdigt, intet step er kommet) og aldrig har haft en titel, fortæller stadig hvad den
  // præsenterer: kaldets egen beskrivelse i nutid — ikke «Tænker». Et tidligere step står fast og vinder over denne reserve.
  const egenBeskrivelse = codeLifecycle && seneste ? describeTool(seneste.name, seneste.input, true, seneste.partialJson, seneste.result, seneste.status) : ''
  const beskrivelse = beskrivelseAktiv
    ? (kandidat || staaendeTitel.current || egenBeskrivelse)
    // En forladt linje bærer modellens etiket for strækningen (Jarvis' egen linje eller den lokale qwen, dømt af serverens værn), og først når den ikke
    // er landet endnu, den mekaniske. 2/12-2026: 0.6.474 lod den mekaniske overtage helt; Bjørn: «beskrivelsen for den efterladte runde skal ikke være
    // mekanisk». `etiketFor` tager den SENESTE rundes etiket i strækningen, og den foregående hvis den endnu ikke er landet.
    : etiket || mekanisk
  // ── Arbejdstrinnene (Bjørn 15/11-2026) ──────────────────────────────────
  // Den AKTIVE runde viser processen, den AFSLUTTEDE viser resultatet.
  // Trinnene udledes af rundens egne `tool_use`-blokke (`lib/rundeTrin.ts`),
  // så et trin kun kan stå der hvis serveren faktisk sendte kaldet.
  const trin = arbejdsTrin(elementer, codeLifecycle ? mekaniskAktiv : aktivRunde)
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
  const roligOvergang = codeLifecycle && codeClosing && !overdraget
  // Kun det man ikke kan se af sig selv: at noget fejlede eller aldrig fik et
  // svar. Antallet og «Fold ud» stod her før, men pilen viser allerede at
  // rækken kan foldes, og tallet sagde intet om udfaldet (Bjørn 15/11-2026).
  const advarsel = aktivRunde || roligOvergang ? '' : trinMeta(trin)
  return (
    <div ref={codeLifecycle ? codePresence.ref : undefined} className="rv-arbejdsrunde"
      {...(codeLook ? { 'data-code-round': '', 'data-round-id': noegleForRunde(elementer, true),
        // Kun den AKTUELLE linje maa melde 'active'/'settling'. En tidligere linje
        // i samme tur er historik, ogsaa naar dens efterfoelger er en taenkeblok
        // der (med vilje) ikke lukker den — se `aktivRunde` ovenfor.
        'data-round-state': !sidste ? 'settled' : codeClosing ? (overdraget ? 'settled' : 'settling') : 'active',
        'data-mechanical-complete': alleKaldFaerdige ? 'true' : 'false',
        ...(runtime ? { 'data-runtime-aktivitet': runtime.aktivitet, 'data-efterfoelger-synlig': efterfoelgerSet ? 'true' : 'false', 'data-efterfoelger-findes': runtime.efterfoelgerFindes ? 'true' : 'false' } : {}) } : {})}
      // Code Mode: synligheden ejes af `data-round-state` (livscyklussen), ikke
      // af pacerens skjul-signal — se `RaekkeTranskript.test.tsx`, «lader
      // rundens livscyklus være uafhængig af pacerens skjul-signal».
      {...(aktivRunde ? { 'data-aktiv-runde': '', 'data-pacing-skjult': !codeLifecycle && skjult ? '' : undefined } : {})}
      {...(!aktivRunde && !roligOvergang && trin.some((t) => t.status === 'failed') ? { 'data-fejl': '' } : {})}
      aria-hidden={!codeLifecycle && aktivRunde && skjult ? true : undefined}
      onTransitionEnd={(e) => {
        // Fadet er slut → den afsluttede linje overtager pladsen.
        if (e.target === e.currentTarget && e.propertyName === 'opacity' && !codeLifecycle && aktivSidste && skjult) setOverdraget(true)
      }}>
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
        {(codeLook ? !overdraget : aktivRunde) && (
          <span className="rv-arbejdsikon" aria-hidden="true">
            <JarvisRing size={15} spinning={!codeLook || aktivRunde} tone="working" />
          </span>
        )}
        <span className={`rv-arbejdsindhold${aktivRunde ? (gpuShimmer ? ' shimmer shimmer-gpu' : ' shimmer') : ''}`}>
          {(codeLook || aktivRunde)
            ? <TitelCrossfade tekst={beskrivelse || (codeLook ? (aktivRunde ? 'Tænker' : 'Tænkte') : '')} aktiv={codeLook ? aktivRunde : true} variant={codeLook ? laesTitelVariant() : 'original'} shimmer={gpuShimmer} className="rv-arbejdsfortaelling" />
            : <span className="rv-arbejdsfortaelling">{beskrivelse}</span>}
          {diff && <DiffStat add={diff.add} del={diff.del} />}
          {(codeLook ? !overdraget : aktivRunde) && typeof (codeLifecycle ? frozenSeconds.current : turSekunder) === 'number'
            ? <span className="rv-rundeur"><RullendeUr sek={(codeLifecycle ? frozenSeconds.current : turSekunder)!} /></span>
            : null}
          {/* Niveau 2: kun det udfald man ikke kan se af sig selv. Den
              afsluttede runde bærer sin syntese; fejl og kald uden svar får
              et ord med på vejen. */}
          {advarsel
            ? <span className="rv-arbejdsmeta">{advarsel}</span>
            : null}
        </span>
        <span className="rv-turC" aria-hidden="true"><FoldPil aaben={aaben} /><span className="rv-glimt-vindue"><FoldPil aaben={aaben} className="rv-ikon-glimt" /></span></span>
      </button>
      {/* Niveau 1-listen er fjernet 1/12-2026 — se kommentaren ved `trin`.
          Linjen bærer selv den levende beskrivelse; trinnene ligger uændret i
          folden (`Arbejdsdetaljer`), som er stedet man læser historikken. */}
      <Arbejdsdetaljer codeLook={codeLook} elementer={elementer} aaben={aaben} streaming={streaming} hale={hale} config={config} beskedId={beskedId} />
    </div>
  )
}

const Arbejdsrunde = memo(ArbejdsrundeImpl, (a, b) =>
  a.streaming === b.streaming && a.hale === b.hale && a.sidste === b.sidste
  && a.turSekunder === b.turSekunder
  && a.codeLifecycle === b.codeLifecycle && a.codeLook === b.codeLook
  && a.skjult === b.skjult && a.workingStep === b.workingStep
  && a.config === b.config && a.beskedId === b.beskedId && a.etiket === b.etiket
  // Runtime-tilstanden og de to overdragelses-signaler SKAL med: uden dem opdateres linjen først når noget andet ændres
  // (målt: overdragelsen kom ca. 65 ms efter efterfølgerens første tegn i stedet for samtidig).
  && a.efterfoelgerSynlig === b.efterfoelgerSynlig
  && sammeRuntime(a.runtime, b.runtime)
  && sammeArbejdsElementer(a.elementer, b.elementer))

function sammeRuntime(a?: RundeTilstand, b?: RundeTilstand): boolean {
  if (a === b) return true
  if (!a || !b) return false
  return a.noegle === b.noegle && a.aktivitet === b.aktivitet && a.mekaniskFaerdig === b.mekaniskFaerdig
    && a.taenkerUnderVejs === b.taenkerUnderVejs && a.afbrudt === b.afbrudt && a.efterfoelgerFindes === b.efterfoelgerFindes
}

/** Shared round-line view inside a turn's work fold. */
export function Arbejdsforloeb({ blocks, streaming, hale = streaming, config, beskedId, rundeEtiketter = {}, tankeResumeer = {}, aktivLinje = true, codeLook = false, codeLifecycle = false, workingStep }: {
  blocks: ContentBlock[]; streaming: boolean; hale?: boolean; config?: ApiConfig; beskedId?: string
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
  /** Tegn runderne med code mode's udseende (ikon, titel-crossfade, code-
   *  styling) uden at give dem code mode's livscyklus. Bruges af chat mode
   *  uden for hoveds fold, hvor runderne laa som raa blokke. */
  codeLook?: boolean
  /** Use the shared first-visible-successor handoff, independently of styling. */
  codeLifecycle?: boolean
  /** Working steppet hoerer til den linje der ER aktiv — ogsaa naar den ligger
   *  her og ikke i den ydre linje. */
  workingStep?: string | null
}) {
  const labels = { ...etiketterFraBlokke(blocks), ...rundeEtiketter }
  // Serverens resumeer supplerer de udledte — samme moenster som `rundeEtiketter`.
  const thoughts = { ...resumeerFraBlokke(blocks), ...tankeResumeer }
  const usedThoughts = new Set<string>()
  const work = blocks.flatMap((b): ContentBlock[] => {
    if (b.type === 'tool_use_summary') return []
    if (b.type === 'text') return [{ ...b, phase: 'commentary', code_answer_protocol: 1, code_answer_start: false }]
    const thought = b.type === 'tool_use' ? thoughts[b.id] : undefined
    if (!thought || usedThoughts.has(thought)) return [b]
    usedThoughts.add(thought)
    return [{ type: 'thinking', thinking: thought }, b]
  })
  // OPDElingen foelger UDSEENDET, ikke livscyklussen (6/12-2026). Uden
  // flaget brydes raekken ved hver mellemtekst, saa tre kald med tekst imellem
  // blev tre selvstaendige rundelinjer — maalt: 3 × `data-code-round` for et
  // forloeb code mode tegner som ÉN runde. `codeLook` betyder netop «vis
  // dette som code mode», og rundeinddelingen er en del af det udseende.
  const sections = opdelArbejdsrunder(opdel(work, true).arbejde, codeLook)
  return <>{sections.map((section, index) => {
    if (section.slags === 'syntese') return <Syntese key={section.noegle ?? `s${index}`} tekst={section.tekst} streaming={streaming} hale={hale} blokId={section.noegle} />
    if (section.slags === 'enkelt') return <Element key={`e${index}`} e={section.element}
      streaming={streaming} hale={hale} config={config} beskedId={beskedId} />
    const erAktiv = aktivLinje && index === sections.length - 1
    return <Arbejdsrunde key={noegleForRunde(section.elementer) ?? index}
      elementer={section.elementer} streaming={streaming} hale={hale} sidste={erAktiv}
      workingStep={erAktiv ? workingStep : undefined}
      codeLook={codeLook} codeLifecycle={codeLifecycle}
      config={config} beskedId={beskedId} etiket={etiketFor(section.elementer, labels)} />
  })}</>
}

function etiketFor(elementer: ArbejdsElement[], etiketter: Record<string, string>): string | undefined {
  for (let i = elementer.length - 1; i >= 0; i--) {
    const e = elementer[i]
    if (e?.slags === 'blok' && e.blok.type === 'tool_use' && etiketter[e.blok.id]) return etiketter[e.blok.id]
  }
  return undefined
}

/** Rundenøglerne en linje rummer, i rækkefølge (en strækning kan rumme flere runder). Tom hvis ingen autoritativ identitet. */
function rundeNoegler(elementer: ArbejdsElement[]): string[] {
  const ud: string[] = []
  for (const e of elementer) {
    if (e.slags === 'blok' && (e.blok.type === 'thinking' || e.blok.type === 'tool_use') && e.blok.roundKey && !ud.includes(e.blok.roundKey)) ud.push(e.blok.roundKey)
  }
  return ud
}

/** Hører steppet til DENNE rundelinje? Med autoritative nøgler afgør de (linjen kan rumme flere runder); ellers (ældre server/udledt) som før. */
function stepHoererTil(stepRunde: string | null | undefined, elementer: ArbejdsElement[]): boolean {
  if (!stepRunde) return true
  const noegler = rundeNoegler(elementer)
  if (noegler.length > 0) return noegler.includes(stepRunde)
  const noegle = noegleForRunde(elementer, true)
  return !noegle || !noegle.startsWith('runde:') || noegle === `runde:${stepRunde}`
}

function noegleForRunde(elementer: ArbejdsElement[], codeLifecycle = false): string | undefined {
  const first = elementer[0]
  // Autoritativ identitet: runtime's `roundKey` er rundens nøgle fra fødslen og ændres aldrig — hverken når et kald
  // kommer til en tænke-linje, eller når tekst og senere runder ankommer.
  if (codeLifecycle) {
    for (const e of elementer) {
      if (e.slags === 'blok' && (e.blok.type === 'thinking' || e.blok.type === 'tool_use') && e.blok.roundKey) return `runde:${e.blok.roundKey}`
    }
  }
  if (codeLifecycle && first?.slags === 'blok' && first.blok.type === 'thinking') {
    if (first.blok.blokId) return `runde:${first.blok.blokId}`
    if (first.noegle) return `runde:${first.noegle}`
  }
  for (const e of elementer) {
    if (e.slags === 'blok' && e.blok.type === 'tool_use') return `runde:${e.blok.id}`
  }
  return undefined
}

function RaekkeTranskriptImpl({
  blocks, streaming, finalAnswerStarted = false, svarRuller, arbejdeEfterSvar = false, beskedId, runId, turId, config, rundeEtiketter,
  elapsedMs = 0, tokens = 0, varighedSekunder = null,
  skjulAktivRunde = false, workingStep, workingStepRunde, runtimeBlokke,
}: {
  /** Den KOMPLETTE blokliste (pacet tekst, men uden visuel afskæring): beslutningsgrundlaget for rundernes tilstand.
   *  `blocks` er det der er VIST; strukturen følger det, tilstanden følger denne. */
  runtimeBlokke?: ContentBlock[]
  /** Serverens nyeste `working_step` — levende kilde til den aktive rundelinje. */
  workingStep?: string | null
  /** Rundens autoritative nøgle som `workingStep` tilhører; en anden rundes beskrivelse vises aldrig. Null/undefined = ukendt (ældre server). */
  workingStepRunde?: string | null
  blocks: ContentBlock[]
  streaming: boolean
  finalAnswerStarted?: boolean
  /** Ruller svaret stadig? Sand til det sidste tegn er vist — ogsaa efter
   *  `message_stop`, hvor paceren indhenter resten. Sene runder venter her. */
  svarRuller?: boolean
  /** Der er kommet arbejde efter svar-låsen; hovedet forbliver foldet. */
  arbejdeEfterSvar?: boolean
  beskedId?: string
  /** Run'et der skrev beskeden. Sammen med `beskedId` den nøgle folden huskes
   *  på, så den overlever overgangen live → persisteret besked. */
  runId?: string | null
  turId?: string | null
  config?: ApiConfig
  rundeEtiketter?: Record<string, string>
  elapsedMs?: number
  tokens?: number
  varighedSekunder?: number | null
  skjulAktivRunde?: boolean
}) {
  // `pause_and_ask` er en besked til brugeren, ikke skjult arbejdsdiagnostik.
  // Hold den derfor ude af arbejdsfolden og stående i transkriptet, mens resten
  // af værktøjssporet stadig kan foldes sammen.
  const inlineQuestions = blocks.filter((blok) => blok.type === 'routine_pause_approval' || (blok.type === 'tool_use' && blok.name === 'pause_and_ask'))
  const transcriptBlocks = inlineQuestions.length > 0
    ? blocks.filter((blok) => blok.type !== 'routine_pause_approval' && !(blok.type === 'tool_use' && blok.name === 'pause_and_ask'))
    : blocks
  const declaredProtocol = transcriptBlocks.some((b) => b.type === 'text' && b.code_answer_protocol === 1)
  const effectiveAnswerStarted = declaredProtocol ? codeAnswerStarted(transcriptBlocks) : finalAnswerStarted
  // Kald uden svar bærer `status: 'running'` videre fra `foldToolResults`, og
  // `arbejdsTrin` gør dem til «afbrudt» når runden ikke længere er aktiv.
  // `afslutForladteKald` må IKKE bruges her: den stempler et kald som «done» så
  // snart der kommer tekst efter det, fordi den læser tekst som «svaret er
  // begyndt». For en rundelinje er det forkert — kaldet kan stadig køre, og
  // «Læser app.ts» blev til «Læste app.ts» (målt 15/11-2026).
  // `effectiveAnswerStarted` sendes ogsaa som SVAR-LAAS: naar serveren har
  // bekræftet at svaret er begyndt, maa et senere vaerktoejskald ikke flytte
  // skillelinjen og goere slutteksten til arbejde (målt 21/11-2026).
  const { arbejde: oprindeligtArbejde, svar, svarSektioner, kald } = opdel(transcriptBlocks, streaming && !effectiveAnswerStarted, effectiveAnswerStarted, true, !streaming && !(svarRuller ?? false))
  const svarSamles = !streaming && !(svarRuller ?? false)
  // ── Skriver en syntese sig lige nu? (målt 27/11-2026) ───────────────────
  //
  // Bjørn: «den aktive rundelinje … nu vises den mens syntesen skrives … den
  // skal komme efter syntesen». Målt i Chromium: i code mode stod R1 med
  // `h=84, o=1, aktiv` gennem HELE syntese B's pacing (285 → 482 tegn). Den
  // fadede aldrig. Årsagen er at `skjulAktivRunde` hænger på pacerens
  // `pacingFaerdig`, og `paceFinalAnswer` er falsk i code mode — så pacingen er
  // «færdig» i samme frame teksten ankommer, og gaten bliver aldrig sand.
  //
  // Signalet her findes i BEGGE modes og kræver ingen pacer: er den nyeste
  // indholdsblok tekst, er det en syntese der skrives. Er den et værktøjskald,
  // er vi i mellemrummet mellem to synteser — og det er præcis dér rundelinjen
  // hører til. `tool_result` og `thinking` springes over: de lander mellem
  // kaldet og syntesen og må ikke få linjen til at poppe tilbage midt i den.
  // Text always stays in the answer lane, and so do the late rounds: they keep
  // their chronological place between the syntheses for the whole life of the
  // turn (the transcript owns the order). Only the fold state decides whether
  // they are visible — see `senRundeSamles` below.
  //
  // MÅLT 27/11-2026 (side-bfbddc76a8): ved turens slutning blev de sene runder
  // KOPIERET ind i foldens arbejdsliste, hvor `opdelArbejdsrunder` smeltede dem
  // sammen med de tidlige runder til én linje i bunden af folden — mens deres
  // egne pladser forblev kollapsede. Udfoldet hoved viste derfor aldrig R1/R2
  // mellem synteserne. Folden bærer nu kun arbejdet FØR svaret; de sene
  // runder tælles stadig med til hovedets tekst og foldbarhed (`arbejdeTilHoved`).
  const arbejde = oprindeligtArbejde
  const senRunder = svarSektioner.flatMap((s) => s.slags === 'runde' ? s.elementer : [])
  const arbejdeTilHoved = svarSamles ? [...oprindeligtArbejde, ...senRunder] : oprindeligtArbejde
  const billedArbejde = streaming
    ? levendeBilledArbejde(afslutForladteKald(blocks, true).flatMap((b) => b.type === 'tool_use' ? [b] : []))
    : null
  const sektioner = opdelArbejdsrunder(arbejde, true, !streaming && !(svarRuller ?? false))
  const rundeTilstandPrNoegle = new Map((runtimeBlokke ? rundeTilstande(runtimeBlokke, streaming) : []).map((r) => [`runde:${r.noegle}`, r]))
  // En linje kan rumme flere runder (en strækning mellem to synteser): tilstanden samles af rundernes egne. Uden autoritative nøgler som før (opslag på linjens nøgle).
  const tilstandForLinje = (elementer: ArbejdsElement[]): RundeTilstand | undefined => {
    const noegler = rundeNoegler(elementer)
    if (noegler.length === 0) return rundeTilstandPrNoegle.get(noegleForRunde(elementer, true) ?? '')
    return samlRunder(noegler.flatMap((k) => { const r = rundeTilstandPrNoegle.get(`runde:${k}`); return r ? [r] : [] }), streaming)
  }
  const synligEfterfoelger = (r: RundeTilstand | undefined) => (r && runtimeBlokke ? efterfoelgerSynlig(runtimeBlokke, blocks, r) : false)
  // Kun en runde der faktisk er sidste sektion ejer den levende bundplads.
  // Når dens syntese lander bagefter, bliver runden stående historisk foran
  // syntesen i stedet for at blive løftet ned under den.
  let sidsteRundeIndex = -1
  for (let i = 0; i < sektioner.length; i++) {
    if (sektioner[i]?.slags === 'runde') sidsteRundeIndex = i
  }
  // Den aktive runde efter foldet. Bjørn 27/11-2026: «runderne og den aktive
  // runde linje skal forsætte udenfor foldet» — også den der kører lige nu.
  // Den skal have samme levende markering som den aktive runde inde i folden,
  // ellers står en kørende runde død uden for hovedet.
  let sidsteSvarRundeIndex = -1
  for (let i = 0; i < svarSektioner.length; i++) {
    if (svarSektioner[i]?.slags === 'runde') sidsteSvarRundeIndex = i
  }
  const aktivSvarRundeIndex = streaming ? sidsteSvarRundeIndex : -1
  // ── PRÆCIS ÉN AKTIV RUNDELINJE (rettet 4/12-2026) ────────────────────────
  //
  // De to markeringer var UAFHÆNGIGE: én for den sidste runde i folden, én for
  // den sidste runde efter svaret. Begge er sande når `streaming` er sand, og så
  // snart en runde findes på BEGGE sider af skillelinjen, stod der to linjer der
  // hver meldte sig som turens ansigt — med hvert sit ur (Bjørn 4/12-2026: «den
  // aktive runde linje i bunden opstår 2 gange og det sker random»). Det var
  // «random» fordi grænsen mellem folden og svaret flytter sig, når der lander
  // en tekstblok mellem to kald.
  //
  // Turen har ét ansigt. Den SENESTE runde i dokumentrækkefølgen ejer det:
  // `svarSektioner` står under `sektioner`, så findes der en runde efter
  // skillelinjen, viger foldens — ellers ville begge lyse samtidig.
  const aktivRundeIndex = streaming && sidsteSvarRundeIndex < 0
    ? sidsteRundeIndex
    : -1
  // Familien pr. kald — SAMME kilde som kroppene (`postFor`), så turens
  // hoved og rækkerne aldrig kan fortælle to forskellige historier.
  const familier = arbejdeTilHoved.flatMap((e) =>
    e.slags === 'blok' && e.blok.type === 'tool_use' ? [postFor(e.blok.name).familie] : [],
  )
  const etiketter = { ...etiketterFraBlokke(blocks), ...(rundeEtiketter ?? {}) }
  // Fold først ved serverens bekræftede grænse, før det første svar-delta.
  // En mellemsyntese må aldrig få headeren til at hoppe ind og ud.
  // Folden huskes på beskedens identitet, ikke på komponentinstansen. Målt
  // 30/10-2026 (`foldRemount.maaling.test.tsx`): et remount nulstillede den —
  // og overgangen live → persisteret ER et remount. `runId` er den fælles
  // nøgle: den levende række har `activeRunId`, den persisterede besked bærer
  // samme id i `run_id`. Uden nøgle opfører den sig som før (rent lokal state).
  const [aabenManuelt, setAabenManuelt] = useFoldHukommelse(runId ?? beskedId, turId)
  // LEVERINGSLOEFTET ER DEN PRAECISE GATE (28/11-2026). `effectiveAnswerStarted`
// svarer paa om serveren HAR erklaeret et svar; `terminalContentVisible` svarer
// paa om den terminale levering faktisk ER synlig. Forskellen er vinduet hvor
// `final_answer_start` er faldet, men den terminale blok endnu er tom i pacet
// output — der maa arbejdet ikke rives vaek, for der er intet svar at folde om.
const terminalVisible = terminalContentVisible(blocks, finalAnswerStarted)
const svarRullerAktiv = svarRuller ?? (streaming && (!terminalVisible || arbejdeEfterSvar))
  const arbejdeKoerer = arbejdeEfterSvar || svarRullerAktiv
  // Ordhalen skal leve mens TEKSTEN ruller — ikke mens SSE-socket'en er aaben.
  // MÅLT 20/11-2026 (Bjørn: «Kan det passe farven forsvinder fra ord
  // animationen efter hoveds fold?»): `MarkdownRenderer` fik kun `streaming`,
  // som bliver falsk ved `message_stop`, mens paceren stadig indhentede de
  // sidste ord. `svarRuller` er sand til det sidste tegn er vist.
  const hale = svarRuller ?? streaming
  // ── Folden lukker naar SVARET FINDES, ikke naar det er faerdigt ──────────
  //
  // VENDT 21/11-2026 (Bjørn: «Hoved folder foerst naar beskeden er faerdig..
  // Det skal ske naar slutbeskeden fortsaetter? Hvad goer GPT?»). Svar: GPT
  // afleder `completed` af om der FINDES assistent-indhold — ikke af om
  // streamen er slut. Deres hoved folder altsaa i det oejeblik svaret begynder,
  // og teksten ruller videre inde i det feredige hoved.
  //
  // Den gamle regel bandt folden til `svarRuller` (sand til sidste tegn), saa
  // arbejdet blev revet vaek i praecis den frame teksten landede — oejets hop.
  // `svarLaas` i `opdel` goer at teksten bliver i `svar` naar den foerst er
  // begyndt, saa der ER et svar at folde om; den tomme flade fra 20/11 kan
  // derfor ikke opstaa her.
  //
  // `arbejdeEfterSvar` er daekket: naar et nyt run arbejder efter svaret, er
  // `svarBegyndt` stadig sand — folden bliver lukket, og hovedet bliver
  // turens ansigt. Det var netop fejlen 20/11 at den sprang OP i stedet.
  const explicitProtocol = declaredProtocol
  // KUN DEN TERMINALE LEVERING AABNER FOLDEN (28/11-2026). En aeldre delvis
  // besvarelse maa ikke lukke hovedet mens den nye terminale blok stadig er tom
  // — praecis den fejl `delivery` blev indfoert for at forhindre. Er der ingen
  // terminal-slot (aeldre relay), gaelder den gamle regel uaendret.
  const harTerminalSlot = blocks.some((b) => b.type === 'text' && b.delivery === 'terminal')
  // Legacy media is deliverable content, not a runtime answer-start signal.
  // Keep active work open until text or the authoritative phase arrives.
  const svarBegyndt = effectiveAnswerStarted || codeAnswerStarted(transcriptBlocks)
    || (!explicitProtocol && (harTerminalSlot
      ? terminalContentVisible(blocks, finalAnswerStarted)
      : svar.some((b) => b.type === 'text' ? b.text.trim().length > 0
        : !streaming && (b.type === 'image' || b.type === 'file' || b.type === 'video'))))
  const svarKlar = runtimeBlokke ? answerPresentationReady(runtimeBlokke, blocks) : svarBegyndt
  const aaben = aabenManuelt ?? (arbejdeKoerer && !svarKlar)
  // Code Mode keeps content through the actual CSS transition, including
  // cancellation and reduced motion, without sharing the pacer's clock.
  const foldPresence = useCodeCollapsePresence(aaben)
  const indholdVises = foldPresence.present
  const turSekunder = streaming ? Math.max(0, Math.floor(elapsedMs / 1000)) : varighedSekunder
  // Invarianten: hovedet er turens resultat og dens fold-knap. Paa en FÆRDIG
  // tur findes det altid — ogsaa naar folden staar aaben, for det er hovedet
  // man folder sammen med. Mens arbejdet koerer, er rundelinjen turens ansigt,
  // og hovedet vises kun hvis folden er lukket (saa det er det eneste ansigt).
  // Den formel daekker begge: der findes ingen tilstand hvor arbejdet er
  // skjult OG hovedet vaek — det var den tomme flade.
  // Before the first model content, the animated mark carries liveness.
  // It is not a work round and must not duplicate the first real round.
  const venterPaaModel = streaming && !effectiveAnswerStarted && !arbejdeEfterSvar
    && !transcriptBlocks.some((block) =>
    block.type === 'text' ? block.text.trim().length > 0
      : block.type === 'thinking' ? block.thinking.trim().length > 0
        : block.type === 'tool_use')
  const visTurhoved =
    (arbejdeTilHoved.length > 0 && (svarBegyndt || !arbejdeKoerer || !aaben))
    || (arbejdeTilHoved.length === 0 && arbejdeKoerer)
  // Tokenfeltet eksisterer først når tælleren faktisk er begyndt. Dermed står
  // der hverken `0 tokens` eller et ensomt `k tokens` ved turstart.
  //
  // Ikke bundet til `streaming` (15/11-2026): hovedet er turens RESULTAT og
  // findes først når folden lukker — netop dér hvor `streaming` kan være
  // falsk. Bandt vi tallet til streamen, ville resultatet mangle sit eget
  // resultat i den fase det ejer. Samme regel som chat mode.
  const visTokens = Number.isFinite(tokens) && tokens > 0
  const turRef = useRef<HTMLButtonElement>(null)
  const huskFold = useFoldPosition(turRef, aaben)

  return (
    <div className="raekkevisning" data-code-lifecycle="">
      {venterPaaModel ? (
        <div className="rv-modelventer" role="status" aria-label="Jarvis tænker">
          <JarvisRing size={15} spinning tone="working" />
        </div>
      ) : null}
      {!venterPaaModel && (visTurhoved || arbejdeTilHoved.length > 0) && (
        <div className="rv-code-hoved" data-synlig={visTurhoved ? 'true' : 'false'} aria-hidden={!visTurhoved}
          {...(!visTurhoved ? { inert: true } : {})}>
        <div className="rv-code-hoved-indre">{visTurhoved && <TurHoved
          knapRef={turRef}
          aaben={aaben}
          koerer={arbejdeKoerer}
          tekst={streaming ? 'Arbejder' : turFortalt(familier, kald, 0)}
          meta={visTokens ? <span className="rv-turMeta">~<RullendeTokens tokens={tokens} /> output</span> : null}
          levende={streaming}
          sekunder={!streaming ? turSekunder : null}
          foldbar={arbejdeTilHoved.length > 0}
          onToggle={() => { huskFold(); setAabenManuelt(!aaben) }}
        />}</div></div>
      )}
      {/* Arbejdsgruppen har sin EGEN gate — ikke hovedets.
          Lå den inde i hovedets fragment, forsvandt arbejdet sammen med det
          hoved det skulle overlevere til, i præcis det øjeblik hovedet blev
          usynligt. Chat mode målte den fejl 14/11-2026 (`.rv-tur` var barn af
          samme gren); code mode arvede den og får samme split her. */}
      {/* Her stod en ventende rundelinje før det første værktøjskald. Den er
          fjernet (Bjørn 27/11-2026): den viste den første rundes tekst uden
          for folden, mens de rigtige rundelinjer står inde i den. Turen har
          ét ansigt uden for folden — hovedet ovenfor — og det bærer turen fra
          første frame via `visTurhoved`. */}
      {arbejde.length > 0 && !venterPaaModel && (
        <div ref={foldPresence.ref} className="rv-gruppe-ydre" data-aaben={aaben ? 'true' : 'false'}
          {...(aaben ? {} : { inert: true })}>
          <div className="rv-gruppe" aria-hidden={!aaben}>
              {indholdVises && sektioner.map((s, i) => {
                if (s.slags === 'syntese') return <Syntese key={s.noegle ?? `syntese:${i}`} tekst={s.tekst} streaming={streaming} hale={hale} blokId={s.noegle} />
                if (s.slags === 'enkelt') return <Element key={i} e={s.element} streaming={streaming} hale={hale} config={config} beskedId={beskedId} />
                const aktiv = i === aktivRundeIndex
                return <Arbejdsrunde key={noegleForRunde(s.elementer, true) ?? i} codeLifecycle
                  runtime={tilstandForLinje(s.elementer)}
                  efterfoelgerSynlig={synligEfterfoelger(tilstandForLinje(s.elementer))}
                  elementer={s.elementer} streaming={streaming} hale={hale} sidste={aktiv}
                  config={config} etiket={etiketFor(s.elementer, etiketter)} beskedId={beskedId}
                  turSekunder={turSekunder} skjult={aktiv && skjulAktivRunde}
                  workingStep={aktiv && stepHoererTil(workingStepRunde, s.elementer) ? workingStep : undefined} />
              })}
          </div>
        </div>
      )}
      {billedArbejde ? <BilledArbejdeAnimation arbejde={billedArbejde} config={config} /> : null}
      {inlineQuestions.length > 0 ? (
        <div className="rv-inline-question">
          <BlocksRenderer
            blocks={inlineQuestions} density="compact" streaming={streaming} hale={hale}
            beskedId={beskedId} config={config}
          />
        </div>
      ) : null}
      {/* Svar-containeren findes fra FØRSTE frame (målt 19/10-2026).
          FØR: den var betinget af `svar.length > 0`, så den opstod i samme
          øjeblik grænsen faldt — og slutsvarets node fik dermed både ny
          container og ny forælder på én gang (målt: `.rv-svar` = 0 før,
          1 efter). En container der allerede står der kan ikke poppe ind.
          Den er tom indtil det første svar-delta, og `:not(:empty)` i CSS'en
          holder marginen væk så længe. */}
      <div className="rv-svar">
        {svarSektioner.map((s, i) => {
          if (s.slags === 'blokke') {
            return (
              <div key={s.noegle} className="rv-svar-tekst">
                <BlocksRenderer blocks={s.blokke} density="compact" streaming={streaming} hale={hale} bevarBlokke
                  beskedId={beskedId} config={config} />
              </div>
            )
          }
          // Runden EFTER foldet tegnes med den SAMME komponent som runderne inde
          // i folden (Bjørn 27/11-2026: «det er runderne efter foldet der skal
          // være lige som dem ingen i»). Faldt den i `svar`, tog
          // `BlocksRenderer`s bobble-sprog den — fast `</>`-ikon, ur, og
          // tænkningen som sin EGEN linje ved siden af. To sprog for den samme
          // ting; nu er der ét.
          const aktiv = streaming && i === aktivSvarRundeIndex
          // Foldetilstanden styrer KUN synlighed og animation: efter turen er
          // runden samlet når hovedet er lukket og åben på sin egen plads når
          // det er foldet ud. Pladsen er den samme hele tiden.
          //
          // Under turen gælder en anden regel (Bjørn 27/11-2026): den linje der
          // ARBEJDER kollapser mens en syntese skriver sig og glider ind igen
          // når syntesen slipper. Kun den aktive linje — en runde der allerede
          // er afsluttet bliver STÅENDE på sin plads gennem resten af turen
          // (Bjørn 27/11-2026: «de efterladte runde linjer … skal jo først
          // forsvinde når turen er slut»). Først når turen er terminal samles
          // de, styret af `svarSamles && !aaben`.
          //
          // Målt 27/11-2026: med `synteseSkriver || !aktiv` kollapsede hver
          // runde der ikke var den nyeste, så de efterladte linjer forsvandt
          // midt i turen — kun ét `false→true`-skift i hele forløbet og intet
          // tilbage. `!aktiv` er derfor væk.
          // EFTERLADT RUNDE STÅR, AKTIV LINJE VIGER (Bjørn 28/11-2026).
//
// Målt 28/11-2026 i Chromium: R1 havde h=0/o=0 netop mens SYNTESE-B blev
// skrevet, og R2 forsvandt på samme måde da SYNTESE-C skrev. Gaten kollapsede
// den SENESTE runde så snart en syntese skrev efter den — men på det tidspunkt
// er runden ikke længere aktiv, den er EFTERLADT, og den skal stå på sin plads
// indtil turen er slut. Det er den samme sammenblanding som foldets `aaben`
// havde: to forskellige ting styret af ét udtryk.
//
// Den aktive STATUSLINJE (`.rv-tur`) viger fortsat mens syntesen skriver — det
// gør `skjulAktivRunde`, ikke denne gate. Under turen kollapser de sene runder
// derfor aldrig; først når turen er terminal samles de, styret af
// `svarSamles && !aaben`.
const samlet = streaming ? false : (svarSamles && !aaben)
            // NØGLEN ER RUNDENS IDENTITET, IKKE DENS INDEKS (målt 28/11-2026).
            //
            // Her stod `key={`r${i}`}`. `svarSektioner` vokser hver gang en ny
            // syntese lander, så indekset flyttede sig — og React remountede
            // runden. Målt i Chromium: R1 stod færdig ved h=84/o=1, blev så
            // nulstillet til h=0/o=0 i samme frame som SYNTESE-B ankom og fadede
            // ind IGEN midt i syntesen. Det er præcis «genopståen»: runden landede
            // korrekt før syntesen og genopstod så. `noegleForRunde` giver
            // `runde:<tool_use-id>`, som er stabil gennem hele turen — samme nøgle
            // som foldens runder bruger.
            const rundeNoegle = noegleForRunde(s.elementer, true) ?? `r${i}`
            return (
              <div key={rundeNoegle} className="rv-sen-runde" data-noegle={rundeNoegle} data-samles={samlet ? 'true' : 'false'}
              aria-hidden={samlet} {...(samlet ? { inert: true } : {})}>
              <div className="rv-sen-runde-indhold">
                <Arbejdsrunde codeLifecycle
                  runtime={tilstandForLinje(s.elementer)}
                  efterfoelgerSynlig={synligEfterfoelger(tilstandForLinje(s.elementer))}
                  elementer={s.elementer} streaming={streaming} hale={hale} sidste={aktiv}
                  config={config} etiket={etiketFor(s.elementer, etiketter)} beskedId={beskedId}
                  turSekunder={turSekunder} skjult={aktiv && skjulAktivRunde}
                  workingStep={aktiv && stepHoererTil(workingStepRunde, s.elementer) ? workingStep : undefined} />
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

export const RaekkeTranskript = memo(RaekkeTranskriptImpl)
