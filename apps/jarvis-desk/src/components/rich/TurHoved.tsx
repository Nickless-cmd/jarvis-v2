/**
 * Turens hoved — den ENESTE vandrette streg i samtalen.
 *
 * ## Hvorfor den er delt
 *
 * Code mode og chat mode havde hver sin implementering. Chat-modens var en bar
 * `<div>` uden streg, uden shimmer og uden fold-pil, så de to visninger drev
 * fra hinanden i det øjeblik de blev bygget (målt 17/10-2026: chat viste
 * `.chat-flow-activity`, code viste `.rv-tur`). Bjørn valgte at de skal dele
 * komponenten, ikke bare ligne hinanden — så de ikke KAN divergere igen.
 *
 * ## Kontrakten
 *
 * Højde 33px, tekst i `--rv-tertiary` og fold-pilen i `--fg-3`. Hovedet er
 * bevidst roligt: den levende animation bor i den aktive rundelinje, så to
 * samtidige shimmerfelter ikke konkurrerer.
 *
 * ## Ingen skillestreg (15/11-2026)
 *
 * Hovedet havde en 1px streg under sig, som gled ind når arbejdet begyndte.
 * Bjørn fjernede den i chat mode 14/11 («fjern skill linjen mellem hoved og
 * besked») og i code mode 15/11. Hovedet er en LABEL over indholdet, ikke en
 * selvstændig blok med en streg under — og uden stregen er `skillelinje`,
 * `@keyframes rv-skillelinje-ind` og `::after`-reglen også døde, så de er
 * fjernet frem for at stå som en kapacitet ingen flade kalder.
 */
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode, type Ref } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { formaterTurTid } from '../../lib/turTid'
import {
  visuelTransitionTilCss,
  type VisuelTransition,
} from '../../lib/visuelTransition'
import { HURTIG_OPDATERING_MS, klassificerTitelSkift, type TitelSkift } from '../../lib/titelSkift'
import { titelTegn } from './titelTegn'
import { PACE_GULV } from '../../lib/paceRate'
import { RullendeTid } from './RullendeTid'
import '../../styles/turhoved.css'

export interface TitelCrossfadeProps {
  /** Serverens aktuelle, sandfærdige arbejdstrin. */
  tekst: string
  /** Kun levende rundelinjer får loftets genstart. */
  aktiv?: boolean
  /** Maksimal tid før den samme titel får en ny transition. */
  intervalMs?: number
  /** Én eksklusiv tids- eller fjedermodel med crossfade som boolsk flag. */
  transition?: VisuelTransition
  className?: string
  /**
   * `original` (standard): hvert servertrin remounter titlen med 180 ms-fade — uændret, bruges af Chat Mode og alle andre flader.
   * `organisk`: små skift sker næsten umærkeligt, store får en blød crossfade, og hurtige opdateringer slås sammen uden at genstarte
   * animationen. Teksten viser altid det nyeste trin; der opbygges ingen kø.
   * `glid`: som `organisk`, men skiftet er et SIDELÆNS glid — den gamle tekst glider mod venstre og fader ud, den nye glider ind fra højre og fader ind (Bjørn 2/12-2026:
   * «de kommer i blink … <-- step -->»). Den gamle tekst er et pseudo-element (`data-forrige` + `::before`), så DOM og tekstindhold kun rummer det nyeste trin.
   * Kun den aktive rundelinje i Code Mode vælger den (standard); `organisk` og `original` er stadig valgbare.
   */
  variant?: 'original' | 'organisk' | 'glid'
  /** Kun `glid`: et lysbånd af selve teksten glider hen over titlen på compositoren (`.shimmer-v`/`.shimmer-i` i raekkevisning.css). Kopien er `data-t` + `::before`, så `textContent` er uændret. */
  shimmer?: boolean
  /** Kun den aktive rundelinjes tekst paces. */
  pace?: boolean
  efterTitel?: () => void
  paceRateRef?: { current: number }
}

/** Skift tættere end dette (ms) på forrige glids start opdateres på stedet. */
const GLID_HURTIG_MS = 250

const TITEL_TRANSITION = {
  model: 'duration',
  durationMs: 180,
  curve: 'ease-out',
  crossfade: true,
} satisfies VisuelTransition

function useTitelPace(tekst: string, aktiv: boolean, rateRef?: { current: number }) {
  const tegn = useMemo(() => titelTegn(tekst), [tekst])
  const maal = tegn.length
  const [cursor, setCursor] = useState(() => ({ kilde: tekst, vist: aktiv ? 0 : tegn.length }))
  const cursorRef = useRef(cursor)
  cursorRef.current = cursor
  if (aktiv && cursor.kilde !== tekst) {
    const gamle = titelTegn(cursor.kilde)
    let faelles = 0
    while (faelles < cursor.vist && faelles < tegn.length && gamle[faelles] === tegn[faelles]) faelles++
    setCursor({ kilde: tekst, vist: aktiv ? faelles : tegn.length })
  }
  const antal = cursor.kilde === tekst ? cursor.vist : 0
  useEffect(() => {
    const start = cursorRef.current
    if (!aktiv || start.kilde !== tekst || start.vist >= maal) return
    let frame = 0
    let sidst = 0
    let kredit = 0
    let position = start.vist
    const tick = (nu: number) => {
      const dt = sidst ? Math.min((nu - sidst) / 1000, 0.05) : 1 / 60
      sidst = nu
      // Samme grundtempo som svarstrømmen. Korte titler får et læsbart loft,
      // selv hvis svarets indhentningsrate midlertidigt er meget høj.
      const rate = Math.min(96, Math.max(PACE_GULV, rateRef?.current || PACE_GULV))
      kredit += rate * dt
      const skridt = Math.floor(kredit)
      if (skridt > 0) {
        kredit -= skridt
        position = Math.min(maal, position + skridt)
        setCursor((forrige) => forrige.kilde === tekst && forrige.vist < position
          ? { kilde: tekst, vist: position } : forrige)
      }
      if (position < maal) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [tekst, aktiv, maal, rateRef])
  return {
    synlig: aktiv ? tegn.slice(0, antal).join('') : tekst,
    skriver: aktiv && antal < maal,
  }
}

/**
 * Rundelinjens titeltransition som et loft — ikke et ur der roterer fraser.
 *
 * En ny servertekst skifter straks: det er den primære trigger, og den eneste
 * der kan skifte titlen til noget nyt. Loftet er et VAERN og armes én gang pr.
 * tekst; det fyrer kun hvis der er kommet en anden tekst at skifte til.
 *
 * ## Hvorfor loftet ikke må genarme sig selv (målt 18/11-2026)
 *
 * Stod `vist.transition` i dependency-arrayet, genarmede timeren sig selv, så
 * den fyrede hvert 3,5 s på UÆNDRET tekst. Målt i Chromium: 3 re-fades på 11
 * sekunder hvor teksten aldrig skiftede. Det er en puls, ikke en crossfade —
 * og da vores kilde er serverens `working_step` (målt median 7,22 s mellem
 * ægte skift), ville titlen blinke cirka dobbelt så ofte som sandheden skifter.
 * Hos ChatGPT er `texts` en liste forudskrevne fraser, så et fast ur kan
 * «avancere»; vi har præcis én sand tekst, så der er intet at avancere til.
 *
 * `data-crossfade` er flaget på den ene eksisterende transition; komponenten
 * renderer aldrig to overlappende titler.
 */
export function TitelCrossfade({
  tekst,
  aktiv = false,
  intervalMs = 3500,
  transition = TITEL_TRANSITION,
  className = '',
  variant = 'original',
  shimmer = false,
  pace = false,
  paceRateRef,
  efterTitel,
}: TitelCrossfadeProps) {
  const pacet = useTitelPace(tekst, aktiv && pace, paceRateRef)
  useEffect(() => {
    if (!aktiv || !efterTitel || pacet.skriver) return
    const pause = setTimeout(efterTitel, 320)
    return () => clearTimeout(pause)
  }, [aktiv, efterTitel, pacet.skriver, tekst])
  // The departing label may be interrupted halfway through a working step.
  // Never reveal the unpainted suffix through the outgoing pseudo-element.
  const painted = useRef('')
  useLayoutEffect(() => { painted.current = pacet.synlig }, [pacet.synlig])
  const [vist, setVist] = useState<{ tekst: string; transition: number; skift: TitelSkift | null; forrige?: string }>({ tekst, transition: 0, skift: null })
  const sidsteStart = useRef(0)
  const transitionCss = visuelTransitionTilCss(transition)
  const transitionStyle = {
    '--titel-transition-varighed': `${transitionCss.durationMs}ms`,
    '--titel-transition-kurve': transitionCss.easing,
  } as CSSProperties

  // Serverens trin er den primære trigger og skal kunne ses i samme render.
  if (vist.tekst !== tekst) {
    if (variant === 'glid') {
      const nu = typeof performance !== 'undefined' ? performance.now() : Date.now()
      if (vist.transition > 0 && nu - sidsteStart.current < GLID_HURTIG_MS) {
        // Næsten samtidige skift: teksten opdateres på stedet, så glidet ikke genstarter i hakker. Altid det nyeste trin, ingen kø.
        setVist({ ...vist, tekst })
      } else {
        sidsteStart.current = nu
        setVist({ tekst, transition: vist.transition + 1, skift: klassificerTitelSkift(vist.tekst, tekst), forrige: pace && aktiv ? painted.current : vist.tekst })
      }
    } else if (variant === 'organisk') {
      const nu = typeof performance !== 'undefined' ? performance.now() : Date.now()
      const skift = klassificerTitelSkift(vist.tekst, tekst)
      const hurtig = vist.transition > 0 && nu - sidsteStart.current < HURTIG_OPDATERING_MS
      if (skift === 'lille' || hurtig) {
        // Samme node, ingen ny animation: teksten opdateres på stedet (en igangværende fade fortsætter uforstyrret).
        setVist({ ...vist, tekst })
      } else {
        sidsteStart.current = nu
        setVist({ tekst, transition: vist.transition + 1, skift })
      }
    } else {
      setVist({ tekst, transition: vist.transition + 1, skift: null })
    }
  }

  // Loftet er et værn, ikke et ur: det armes ÉN gang pr. ny tekst og fyrer
  // kun hvis der er kommet en anden tekst at skifte til. Uændret tekst giver
  // ingen re-fade og ingen ny timer.
  useEffect(() => {
    if (variant === 'organisk' || !aktiv || intervalMs <= 0) return
    const timer = window.setTimeout(() => {
      setVist((nu) => (nu.tekst === tekst ? nu : { ...nu, transition: nu.transition + 1 }))
    }, intervalMs)
    return () => window.clearTimeout(timer)
  }, [aktiv, intervalMs, tekst, variant])

  const synligTekst = pace && aktiv && vist.tekst === tekst ? pacet.synlig : vist.tekst

  if (variant === 'glid') {
    // Wrapperen nøgles på overgangen, så ::before (den gamle tekst) og den indglidende tekst starter sammen; en ny overgang genstarter begge.
    return (
      <span
        key={vist.transition}
        className={`rv-titelCrossfade rv-titelGlid${className ? ` ${className}` : ''}`}
        {...(vist.forrige ? { 'data-forrige': vist.forrige } : {})}
      >
        <span
          className="rv-titelCrossfadeTekst rv-titelGlidInd"
          style={transitionStyle}
          {...(pacet.skriver && pace ? { 'data-titel-pacing': '' } : {})}
          {...(vist.skift && vist.forrige ? { 'data-titel-skift': vist.skift } : {})}
        >
          {synligTekst}
          {shimmer ? <span className="shimmer-v" aria-hidden="true"><span className="shimmer-i" data-t={synligTekst} /></span> : null}
        </span>
      </span>
    )
  }

  return (
    <span className={`rv-titelCrossfade${className ? ` ${className}` : ''}`}>
      <span
        key={vist.transition}
        className="rv-titelCrossfadeTekst"
        style={transitionStyle}
        {...(pacet.skriver && pace ? { 'data-titel-pacing': '' } : {})}
        {...(variant === 'organisk'
          ? (vist.skift && transitionCss.crossfade ? { 'data-titel-skift': vist.skift } : {})
          : (vist.transition > 0 && transitionCss.crossfade ? { 'data-crossfade': '' } : {}))}
      >
        {synligTekst}
      </span>
    </span>
  )
}

/** Fold-pilen. Et RIGTIGT ikon — ikke teksttegnet ▸/▾ (Bjørn 23/9-2026:
 *  «slippe for ▸ som ikon og så bare bruge den rigtige >»).
 *
 *  Retningen skiftes ved at BYTTE ikonet frem for at rotere det, så stregen
 *  står skarp i begge tilstande — samme greb som forlægget
 *  (DisclosureRow.tsx:68: `leading = open ? <Chevron/> : icon`). */
export function FoldPil({ aaben, className }: { aaben: boolean; className?: string }) {
  return aaben
    ? <ChevronDown className={className} size={14} strokeWidth={1.75} />
    : <ChevronRight className={className} size={14} strokeWidth={1.75} />
}

export interface TurHovedProps {
  /** Linjen der står i hovedet. Klippes med ellipse — ombrydes aldrig. */
  tekst: string
  aaben: boolean
  onToggle: () => void
  /** Markerer at turen kører. Giver ingen shimmer; den bor i rundelinjen. */
  koerer?: boolean
  /** Turens forløbne sekunder. Vises som `42s` / `1m 5s`; `null` = intet ur. */
  sekunder?: number | null
  /** Levende metadata i ENDEN af hovedet, efter uret — fx code-turens
   *  rullende token-tal. Det er turens resultat, ikke en del af varigheden,
   *  så det må ikke stå mellem «Tænkte» og sekunderne (14/11-2026). */
  meta?: ReactNode
  /** Om turen stadig er i gang i DENNE session. Sætter `data-levende`, som er
   *  det eneste der må starte indglidnings-animationen.
   *
   *  Uden den skelnen animerer stregen ved hver mount — også når persisteret
   *  historik genindlæses. Målt 30/10-2026 i Chromium: 20 persisterede ture
   *  gav 20 `animationstart`-events ved reload, og én React-remount gen-fyrer
   *  animationen midt i en samtale. `koerer` duede ikke som markør, fordi den
   *  slukker når svaret begynder at streame. */
  levende?: boolean
  /** Om der er noget at folde. `false` = hovedet er kun en skillestreg med
   *  uret, og fold-pilen skjules, så den ikke lover et indhold der ikke er der
   *  (Bjørn 17/10-2026: hovedet skal stå der også på ture uden værktøjskald). */
  foldbar?: boolean
  /** Hovedet overtager først ansigtet, når arbejdet foldes ind. */
  skjult?: boolean
  knapRef?: Ref<HTMLButtonElement>
}

export function TurHoved({
  tekst, aaben, onToggle, koerer = false, sekunder = null, meta,
  levende = false, foldbar = true, knapRef, skjult = false,
}: TurHovedProps) {
  const tilstand = {
    hidden: skjult,
    ...(koerer ? { 'data-koerer': '' } : {}),
    ...(levende ? { 'data-levende': '' } : {}),
  }
  const indhold = (
    <>
      <span className="rv-turIndhold">
        <span className="rv-turTekst">{tekst}</span>
        {/* Uret hører til teksten («Tænkte 12s»), meta hører til RESULTATET og
            står derfor i enden. Bjørn 14/11-2026: token-tallet «hørte til i
            enden af turhoved». Stod det før uret, læste linjen som om tallet
            var en del af varigheden. */}
        {typeof sekunder === 'number' ? (
          <RullendeTid tekst={formaterTurTid(sekunder)} />
        ) : null}
        {meta}
      </span>
      {foldbar ? (
        <span className="rv-turC" aria-hidden="true">
          <FoldPil aaben={aaben} />
        </span>
      ) : null}
    </>
  )

  // Uden indhold at folde er hovedet ikke en knap. En knap der ikke gør noget
  // er en løgn i tabulatorrækkefølgen — samme streg, ingen affordance.
  if (!foldbar) {
    return (
      <div className="rv-tur rv-tur--statisk" {...tilstand}>
        {indhold}
      </div>
    )
  }

  return (
    <button
      type="button"
      ref={knapRef}
      className="rv-tur"
      aria-expanded={aaben}
      {...tilstand}
      onClick={onToggle}
    >
      {indhold}
    </button>
  )
}
