import { galleryPending } from './galleryPending'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ContentBlock } from './sseProtocol'
import { scanFences, type FenceSpan } from './fenceScanner'
import { naesteRate, startPace, PACE_GULV, PACE_ANKOMST_VINDUE_S, type RateTilstand } from './paceRate'

/** Læsbar grundhastighed. Et svar der lander i ét hug må ikke blinke frem. */
const BASE_CODE_POINTS_PER_SECOND = PACE_GULV
/** 29/10-2026: det faste hastighedsloft er VÆK.
 *
 *  Det hed `MAX_CODE_POINTS_PER_SECOND = 180` og var sat 20/10 for at undgå et
 *  18,8 s hængevindue. Det ramte rigtigt — men det ramte ikke problemet: skrev
 *  modellen hurtigere end 180 tegn/s, voksede efterslæbet gennem HELE svaret,
 *  og pacen indhentede aldrig. Målt: 2000 tegn tog 15,07 s at rulle ud mens
 *  serveren havde sendt alt på under et sekund. Det er den «svaret streames
 *  færdigt inde i hoved» Bjørn beskrev.
 *
 *  Hastigheden bor nu i `paceRate.ts` og følger ANKOMSTEN, justeret mod
 *  efterslæbet — samme model som Codex desktop bruger (målt 29/10-2026). Den
 *  kan ikke komme bagud, og derfor er der intet vindue at skjule. */
/** Hårdt loft pr. frame. En tabt frame må ikke blive et spring.
 *
 *  Loftet er nu et GULV for hvor lille et trin må være, ikke et tag: den
 *  effektive grænse beregnes som `rate × MAX_FRAME_DELTA_S` i tick'et. Uden
 *  det ville 6 tegn/frame ved 60 fps klippe kurven ved 360 tegn/s og dermed
 *  gøre den adaptive rate uhåndhævet — samme fælde som 20/10. */
const MAX_CODE_POINTS_PER_FRAME = 6
/** Længste frame-afstand vi regner med. En lang pause må ikke give et spring. */
const MAX_FRAME_DELTA_S = 0.1
/** Give a fast, already completed work round time to be perceived at the front. */
const WORK_FRONT_MS = 160
// Backstops for older WebViews and animations suspended by the browser.
const ARRIVAL_FALLBACK_MS = 180
const ARRIVAL_LIMIT_MS = 1000

export interface ChatPacingOptions {
  live: boolean
  /** Transport can still supply an attachment for a marked answer slot. */
  publicationOpen?: boolean
  finalAnswerStarted: boolean
  /** Vis hele det modtagne mål i samme render som turen går til `done`. */
  flush?: boolean
  /** Pace også levende synteser før serveren kender slutsvarsgrænsen. */
  paceAllText?: boolean
  runId?: string | null
  /** Only observe arrivals in this turn, never other messages or tabs. */
  surfaceHost?: { current: HTMLElement | null }
  /** Får pacerens øjeblikkelige rate skrevet ind hvert frame.
   *
   *  En ref og ikke en returværdi: raten ændrer sig næsten hvert frame, og et
   *  React-state ville re-rendre rækken 60 gange i sekundet. Kalderen læser
   *  den i sin egen frame-løkke og skriver den på DOM'en — se `paceFade.ts`. */
  rateRef?: { current: number }
}

interface Cursor {
  key: string
  shown: string
}

function codePoints(value: string): string[] {
  return Array.from(value)
}

/** Er denne fence en `jarvis-ui`-flade?
 *
 *  `FenceSpan` bærer ikke info-strengen, så den læses fra åbningslinjen.
 *  Uden dette tjek ville ALLE fences (mermaid, kode) blive sprunget over, og
 *  et almindeligt kodeblok-eksempel ville lande i ét hug midt i et svar der
 *  ellers ruller roligt. */
function erFlade(target: string, span: FenceSpan): boolean {
  const slut = target.indexOf('\n', span.start)
  const aabning = target.slice(span.start, slut < 0 ? target.length : slut)
  return aabning.includes('jarvis-ui')
}

/**
 * Hvor skal cursoren lande, hvis næste skridt rammer en `jarvis-ui`-flade?
 *
 * `null` = ingen flade i vejen, rul normalt.
 * Først vises teksten frem til hegnet. Ved hegnet springer vi kun til
 * slutningen når fladen er komplet, så halv JSON aldrig kommer på skærmen.
 *
 * Springet flytter cursoren FREM i den samme streng, så `shown` er stadig et
 * præfiks af `target` — kontrakten hele hooket bygger på.
 */
function fladeSpring(
  target: string,
  offset: number,
  step: number,
  hold: boolean,
): FenceSpan | null {
  for (const span of scanFences(target)) {
    if (span.end <= offset) continue          // allerede passeret
    if (!erFlade(target, span)) continue      // ikke en flade — rør den ikke
    if (offset >= span.start) {
      // Inde i fladen. Kan kun ske hvis et tidligere spring blev klippet.
      return span.closed || hold ? span : null
    }
    if (offset + step <= span.start) return null   // næste skridt rammer ikke
    // Næste skridt ville lande inde i fladen.
    return span.closed || hold ? span : null
  }
  return null
}

/**
 * Paces all final text blocks as one continuous stream; every non-text block
 * stays immediate.
 *
 * ## Hvorfor pacingen ikke må slippe ved `message_stop`
 *
 * Første udgave krævede `live` for at fortsætte. Men `live` bliver falsk i det
 * øjeblik turen slutter, og så faldt resten af svaret ud i ÉN tegning — det er
 * «slutbeskeden bliver dumpet» (Bjørn 17/10-2026). Et svar der er ved at rulle
 * færdig skal rulle færdig; strømmens slutning er ikke en grund til at kaste
 * det sidste op på skærmen.
 *
 * Undtagelsen er en PERSISTERET besked, der monteres efter turen. Den blev
 * ikke streamet for øjnene af nogen og skal vise hele svaret straks — derfor
 * fortsætter vi kun hvis blokken faktisk blev set live i denne mount.
 *
 * ## Hvorfor hastigheden er tidsbaseret
 *
 * Et loft på «N kodepunkter pr. frame» er en hastighed der afhænger af
 * skærmens opdateringsfrekvens, og ved 60 fps betød 60/frame 3.600 tegn i
 * sekundet: hele svaret på under et sekund, hvilket læses som et dump. Nu
 * måles der i kodepunkter pr. SEKUND, og efterslæbet fordeles over
 * `CATCH_UP_SECONDS` i stedet for at blive sprunget over.
 */
export function useChatPacedBlocks(
  blocks: readonly ContentBlock[],
  options: ChatPacingOptions,
): ContentBlock[] {
  // Nøglen er TUREN, ikke runnet (28/10-2026). Kalderen sender en nøgle der
  // er stabil gennem hele turen; et follow-up-run må ikke give en ny nøgle,
  // for så nulstilles cursoren og svaret paces FORFRA. Se `paceNoegle` i
  // `ChatFlowPresentation`. Herunder er reglen derfor simpel: nøglen skifter
  // → teksten er en anden → cursoren starter tom.
  const key = `${options.runId ?? 'current'}:chat-text`
  const harTekst = blocks.some((block) => block?.type === 'text' && block.text)
  const paceNu = options.paceAllText || options.finalAnswerStarted

  // Blev denne tekst faktisk PACET live? — ikke «var komponenten live?».
  //
  // Målt 20/10-2026 (Bjørn: «det rå svar vises over det pacede svar»): `active`
  // krævede `textIndices.length > 0`, og den var afledt af `finalAnswerStarted`.
  // Et run hvor fold-signalet aldrig blev sat faldt derfor tilbage til
  // `return blocks` i det øjeblik `streaming` blev falsk — hele svaret i ÉN
  // frame, oven på den pacede linje der stadig rullede. Samme familie som
  // tom-tekstkøen i SSE-relæet: et signal der kan udeblive må ikke styre om
  // noget allerede synligt bliver revet væk.
  const liveRef = useRef('')
  if (options.live && paceNu && harTekst) liveRef.current = key
  const harVaeretLive = liveRef.current === key

  const paceTekst = paceNu || harVaeretLive
  const textIndices = paceTekst
    ? blocks.flatMap((block, index) => block?.type === 'text' ? [index] : [])
    : []
  // Serveren kan dele ét markdown-svar over flere content blocks. Den gamle
  // kode pacede kun den SIDSTE blok; alt før den blev derfor dumpet ind, og
  // kun de sidste linjer så streamede ud. Én samlet målstreng giver ét ur og
  // én læsekurve hen over samtlige tekstblokke.
  const target = textIndices.map((index) =>
    (blocks[index] as Extract<ContentBlock, { type: 'text' }>).text).join('')
  // The text cursor spans the whole turn. Stop it at a work boundary for a
  // frame so a large delta cannot reveal the next synthesis in the same frame
  // that first reveals its work round.
  const workBoundaries: number[] = []
  let textLength = 0
  let workAfterText = false
  for (const block of blocks) {
    if (block?.type === 'text') {
      if (workAfterText && textLength > 0 && block.text) workBoundaries.push(textLength)
      textLength += codePoints(block.text).length
      workAfterText = false
    } else if (block?.type === 'tool_use' || block?.type === 'thinking') {
      workAfterText = true
    }
  }
  // Only an explicit answer marker binds a publication to prose. File names,
  // tool completion order and the diagram's content cannot establish placement.
  const markers: Array<{ id: string; start: number; end: number; closed: boolean }> = []
  if (options.finalAnswerStarted && target.includes('⟦flade:')) {
    const images = new Set(blocks.flatMap(b => b?.type === 'image' && b.attachment_id ? [b.attachment_id] : []))
    const files = new Set(blocks.flatMap(b => (b?.type === 'file' || b?.type === 'video') && b.attachment_id ? [b.attachment_id] : []))
    let offset = 0
    for (const index of textIndices) {
      const block = blocks[index]
      if (block?.type !== 'text') continue
      if (block.phase !== 'commentary') {
        for (const match of block.text.matchAll(/⟦flade:([A-Za-z0-9_.:-]{1,128})⟧/g)) {
          const id = match[1]!
          if (files.has(id) || (!images.has(id) && !options.publicationOpen)) continue
          const start = offset + match.index!
          markers.push({ id, start, end: start + match[0].length, closed: images.has(id) })
        }
      }
      offset += block.text.length
    }
  }
  const [cursor, setCursor] = useState<Cursor>({ key: '', shown: '' })
  const cursorRef = useRef(cursor)
  cursorRef.current = cursor

  const active = textIndices.length > 0 && target.length > 0 && (options.live || harVaeretLive)

  const latest = useRef({ active, key, target, hold: options.live, workBoundaries, markers })
  latest.current = { active, key, target, hold: options.live, workBoundaries, markers }
  const frame = useRef<number | null>(null)
  const sidst = useRef(0)
  const kredit = useRef(0)
  // Ankomstmålingen (29/10-2026): hvor mange kodepunkter kom der siden sidste
  // frame, og hvad er den glattede rate. `maal`/`tid` er den forrige måling —
  // forskellen mellem dem ER ankomsthastigheden, og `rate` bærer historikken
  // ind i `naesteRate`, så ét stort delta ikke kaster kurven.
  const ankomst = useRef({ maal: 0, tid: 0, rate: BASE_CODE_POINTS_PER_SECOND })
  // Pacerens hukommelse: kildens tempo og et eventuelt fastsat
  // indhentningstempo. Den nulstilles sammen med ankomstmålingen ved et nyt
  // svar — ellers arver svaret det forriges tempo (målt 20/11-2026).
  const paceTilstand = useRef<RateTilstand>(startPace())
  const workFront = useRef<{ key: string; offset: number; since: number } | null>(null)
  const arrival = useRef<{ cursor: Cursor; since: number; imageId?: string; host?: HTMLElement | null; animations?: Animation[] } | null>(null)
  // The frame that advances the cursor can precede React's DOM commit.
  // Bind the committed host now. Soft blink starts in a MutationObserver
  // after layout effects, so sample its animations on the next pacing frame.
  useLayoutEffect(() => {
    const gate = arrival.current
    if (!gate || gate.cursor !== cursor) return
    gate.host = options.surfaceHost?.current
  }, [cursor, options.surfaceHost])
  const seenWorkFronts = useRef(new Set<number>())
  const sidsteKey = useRef('')
  if (sidsteKey.current !== key) {
    sidsteKey.current = key
    sidst.current = 0
    kredit.current = 0
    ankomst.current = { maal: 0, tid: 0, rate: BASE_CODE_POINTS_PER_SECOND }
    paceTilstand.current = startPace()
    workFront.current = null
    arrival.current = null
    seenWorkFronts.current.clear()
  }
  const tickRef = useRef<FrameRequestCallback>(() => undefined)

  tickRef.current = (nu: number) => {
    frame.current = null
    const current = latest.current
    if (!current.active) return

    const previous = cursorRef.current
    // Nøglen kan skifte (nyt run) mens teksten fortsætter. Er den viste tekst
    // stadig et præfiks af målet, beholder vi den — ellers ville pacen starte
    // forfra midt i et svar brugeren allerede læser.
    const prefix = previous.key === current.key ? previous.shown : ''
    const targetPoints = codePoints(current.target)
    const shownPoints = codePoints(prefix)
    const pending = targetPoints.length - shownPoints.length
    if (pending <= 0) return

    if (current.workBoundaries.includes(shownPoints.length)
        && !seenWorkFronts.current.has(shownPoints.length)) {
      seenWorkFronts.current.add(shownPoints.length)
      workFront.current = { key: current.key, offset: shownPoints.length, since: nu }
    }
    const front = workFront.current
    const waitingForWork = front?.key === current.key && front.offset === shownPoints.length
      && current.workBoundaries.includes(front.offset) && nu - front.since < WORK_FRONT_MS
    const gate = arrival.current
    const gallery = gate?.imageId && gate.host?.querySelector?.(
      '.generated-gallery[data-blink-source="' + gate.imageId + '"]')
    const loading = !!gallery && galleryPending(gallery)
    if (!loading && gate?.cursor === previous && !gate.animations && gate.host?.getAnimations) {
      gate.animations = gate.host.getAnimations({ subtree: true }).filter(animation =>
        animation.id === 'jarvis-soft-blink' || ('animationName' in animation &&
          (animation.animationName === 'flade-ankomst' || animation.animationName === 'flade-ankomst-ren')))
    }
    const waitingForSurface = gate?.cursor === previous && current.target.startsWith(prefix)
      && nu - gate.since < (gate.imageId ? 2500 : ARRIVAL_LIMIT_MS)
      && (loading || (gate.animations?.some(a => a.pending || a.playState === 'running') ?? (nu - gate.since < ARRIVAL_FALLBACK_MS)))
    if (waitingForWork || waitingForSurface) {
      sidst.current = nu
      kredit.current = 0
      frame.current = requestAnimationFrame((time) => tickRef.current(time))
      return
    }
    workFront.current = null
    arrival.current = null

    // Sekunder siden sidste frame — grundlaget for et jævnt trin uanset fps.
    const dt = sidst.current > 0
      ? Math.min(MAX_FRAME_DELTA_S, Math.max(0.004, (nu - sidst.current) / 1000))
      : 1 / 60
    sidst.current = nu

    // ADAPTIV HASTIGHED (29/10-2026). Målt med den gamle, faste grænse:
    // 2000 tegn tog 15,07 s at rulle ud, fordi `Math.min(180, …)` klippede
    // indhentningen og efterslæbet derfor voksede gennem hele svaret.
    // Reglen bor i `paceRate.ts` og følger ankomsten, justeret mod
    // efterslæbet — samme model som Codex desktop (målt 29/10-2026).
    const a = ankomst.current
    // ADAPTIV HASTIGHED (29/10-2026). Målt med den gamle, faste grænse:
    // 2000 tegn tog 15,07 s at rulle ud, fordi `Math.min(180, …)` klippede
    // indhentningen og efterslæbet derfor voksede gennem hele svaret.
    // Reglen bor i `paceRate.ts` og følger ankomsten, justeret mod
    // efterslæbet — samme model som Codex desktop (målt 29/10-2026).
    //
    // 30/10-2026 (Bjørn: «Pacen løber for stærkt»): ankomsten måles nu over
    // et VINDUE, ikke pr. frame. Målt pr. frame blev en SSE-chunk på 100 tegn
    // der lander i én 16,7 ms-frame til 6000 tegn/s — ikke 100 tegn — og
    // EMA'en løftede raten til 643 tegn/s, 13,4x grundtempoet, hvor den blev
    // stående resten af svaret. Se `PACE_ANKOMST_VINDUE_S`.
    const vokset = targetPoints.length - a.maal
    const dtAnkomst = a.tid > 0 ? (nu - a.tid) / 1000 : 0
    const vindueUde = dtAnkomst >= PACE_ANKOMST_VINDUE_S
    const maaltAnkomst = vokset > 0 && vindueUde ? vokset / dtAnkomst : null
    if (vindueUde || a.tid === 0) {
      // Vinduet starter forfra fra NU — også når intet nyt landede, så et
      // dødt vindue ikke akkumuleres ind i det næste.
      a.maal = targetPoints.length
      a.tid = nu
    }
    const svar = naesteRate({
      pending,
      forrigeRate: a.rate,
      ankomst: maaltAnkomst,
      dt,
      tilstand: paceTilstand.current,
    })
    const rate = svar.rate
    a.rate = rate
    paceTilstand.current = svar.tilstand
    if (options.rateRef) options.rateRef.current = rate
    // Bevar brøkdelen mellem frames. `ceil` eller et minimum pr. frame gør
    // ellers 48 tegn/s til mindst 60 tegn/s på en 60 Hz-skærm og endnu mere
    // på hurtigere paneler. Kreditten giver samme rolige tempo uanset fps.
    //
    // Loftet pr. frame FØLGER raten: et fast 6 ville klippe kurven ved 360
    // tegn/s og gøre den adaptive rate uhåndhævet — samme fælde som 20/10,
    // hvor et frame-loft på 2 gjorde hastighedsloftet virkningsløst.
    const maksPrFrame = Math.max(
      MAX_CODE_POINTS_PER_FRAME,
      Math.ceil(rate * MAX_FRAME_DELTA_S),
    )
    kredit.current = Math.min(maksPrFrame, kredit.current + rate * dt)
    const step = Math.min(maksPrFrame, Math.floor(kredit.current))
    if (step <= 0) {
      frame.current = requestAnimationFrame((time) => tickRef.current(time))
      return
    }
    kredit.current -= step

    // 29/10-2026 (Bjørn): «kode boksen der udvider sig og så blink».
    //
    // Paceren er blind for struktur: den rullede rå JSON ind i en åben fence,
    // og `stabilizeStreamingMarkdown` lukkede fencen midlertidigt, så
    // react-markdown så en LUKKET kodeblok med halv JSON og voksede en
    // kodeboks. Nu springes en komplet flade over i ét spring, og en ukomplet
    // flade holder cursoren stille — så JSON'en aldrig bliver synlig.
    //
    // Springet sker EFTER `step` er beregnet og er derfor ikke bundet af
    // `MAX_CODE_POINTS_PER_FRAME`: et loft pr. frame må ikke gøre et spring
    // umuligt. `prefix.length` er en UTF-16-offset (fence-scanneren regner i
    // UTF-16), mens cursoren tæller kodepunkter — derfor konverteres tilbage.
    const nextWorkBoundary = current.workBoundaries.find(pos => pos > shownPoints.length)
    const fence = fladeSpring(current.target, prefix.length, step, current.hold)
    const marker = current.markers.find(m => m.end > prefix.length
      && m.start < prefix.length + targetPoints.slice(shownPoints.length, shownPoints.length + step).join('').length)
    const surface = marker && (!fence || marker.start < fence.start) ? marker : fence
    if (surface !== null) {
      const spring = prefix.length < surface.start ? surface.start : surface.closed ? surface.end : prefix.length
      const unboundedSpringPoints = spring === prefix.length
        ? shownPoints.length
        : codePoints(current.target.slice(0, spring)).length
      const springPoints = nextWorkBoundary == null ? unboundedSpringPoints : Math.min(unboundedSpringPoints, nextWorkBoundary)
      if (springPoints <= shownPoints.length) {
        // Fladen er ikke komplet endnu. Kreditten gives tilbage, så
        // akkumulatoren ikke går i baglås mens cursoren venter.
        kredit.current = Math.min(maksPrFrame, kredit.current + step)
        frame.current = requestAnimationFrame((time) => tickRef.current(time))
        return
      }
      const sprunget = { key: current.key, shown: targetPoints.slice(0, springPoints).join('') }
      if (surface.closed && sprunget.shown.length === surface.end) {
        arrival.current = { cursor: sprunget, since: nu, imageId: surface === marker ? marker?.id : undefined }
        kredit.current = 0
      }
      if (nextWorkBoundary === springPoints && springPoints < targetPoints.length) {
        seenWorkFronts.current.add(springPoints)
        workFront.current = { key: current.key, offset: springPoints, since: nu }
      }
      cursorRef.current = sprunget
      setCursor(sprunget)
      if (springPoints < targetPoints.length) {
        frame.current = requestAnimationFrame((time) => tickRef.current(time))
      }
      return
    }

    const end = Math.min(targetPoints.length, shownPoints.length + step, nextWorkBoundary ?? Infinity)
    if (nextWorkBoundary === end && end < targetPoints.length) {
      seenWorkFronts.current.add(end)
      workFront.current = { key: current.key, offset: end, since: nu }
    }
    const next = { key: current.key, shown: targetPoints.slice(0, end).join('') }
    cursorRef.current = next
    setCursor(next)

    if (end < targetPoints.length) {
      frame.current = requestAnimationFrame((time) => tickRef.current(time))
    }
  }

  useEffect(() => {
    if (!active || !target) return
    const previous = cursorRef.current
    const shown = previous.key === key ? previous.shown : ''
    if (shown !== target && frame.current === null) {
      frame.current = requestAnimationFrame((time) => tickRef.current(time))
    }
  }, [active, key, target])

  useEffect(() => () => {
    if (frame.current !== null) cancelAnimationFrame(frame.current)
    frame.current = null
  }, [])

  if (options.flush || !active) return blocks as ContentBlock[]
  const shown = cursor.key === key ? cursor.shown : ''
  if (shown === target) return blocks as ContentBlock[]
  let resterende = codePoints(shown).length
  return blocks.map((block) => {
    if (block?.type !== 'text') return block
    const punkter = codePoints(block.text)
    const antal = Math.min(resterende, punkter.length)
    resterende -= antal
    return { ...block, text: punkter.slice(0, antal).join('') } as ContentBlock
  })
}
