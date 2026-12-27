import { useCallback, useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { sentSpace } from './sentSpace'

/** Hvor ofte ruden pinnes til bund mens der arbejdes. */
export const PIN_INTERVAL_MS = 250

/**
 * Hvornår efterslæbet kigger forbi, efter arbejdet er slut (ms fra overgangen).
 *
 * Tre tidspunkter, ikke et interval: det første fanger den vækst der allerede
 * står i DOM'en, de to næste fanger pacingen og de kilder/knapper der dukker op
 * et øjeblik senere. Målt 25/10-2026: den afsluttende pacing sker over ~300 ms,
 * så 350 ms er den sidste relevante prøve — derefter er der intet tilbage at
 * følge, og ruden skal ikke røres igen.
 */
export const EFTERSLAEB_MS: readonly number[] = [0, 120, 350]

/**
 * Hvor langt fra gulvet der stadig tæller som «på gulvet», i px.
 *
 * 25 er DSH's eget tal, læst i kilden — `useScrollFollow(state.followingTail, 25)`
 * (`@deepseek-ai/dsh-client-ui-chat/lib/client.js:4509`). Her stod 120 indtil
 * 29/9-2026. Det var et gæt, og det var for stort: ved 120 px holdt ruden fast i
 * bunden også når man bevidst havde scrollet op for at læse. Det er den slags
 * Bjørn mærker som «ruden stjæler scrollen tilbage».
 */
export const FOELG_TAERSKEL_PX = 25

/**
 * Hvor længe et læser-input må være uafregnet før beslutningen falder.
 *
 * DSH: `SCROLL_SAMPLE_INTERVAL_MS = 500` (`client.js:4291`). Kommer der et
 * `scrollend` før, afregnes der straks — intervallet er kun loftet, ikke ventetiden.
 */
export const SCROLL_SAMPLE_INTERVAL_MS = 500

/**
 * Glidende bundfølgning (21/12-2026). Målt i den kørende desk: native scroll-anchoring
 * (`.bund-anker`) rykker visningen straks når indholdet vokser, så teksten hoppede en
 * linjehøjde (~27 px) op hvert 100–180 ms. Mens der arbejdes slås ankeret fra og en
 * rAF-løkke tager resten af vejen til gulvet med eksponentiel udjævning.
 */
export const GLID_TIDSKONSTANT_MS = 70
/** Længere afstand end dette (fx en ny session) springes, ikke glides. */
export const GLID_MAKS_PX = 400
/**
 * Pin-start og til-bund-pilen (22/12-2026): et valg om at komme til bunden glider i stedet for at springe. Målt i den kørende
 * desk: et svar sendt fra et scrollet-op sted rykkede ~970 px i ÉT billede. Varigheden vokser med afstanden (ease-out cubic),
 * og en afstand over loftet er en ny samtale/indlæsning, som springes.
 */
export const PIN_GLID_MAKS_PX = 6000
export const pinGlidVarighed = (afstandPx: number): number => Math.max(220, Math.min(520, Math.round(200 + afstandPx * 0.12)))
/** Hvor længe løkken lever efter at arbejdet er slut, så pacingens sidste vækst også glider. */
export const GLID_EFTERSLAEB_MS = 700

/** Bevægelser under dette tæller ikke som en ny position (sub-pixel). */
const BEVAEGELSE_EPS = 0.5

/**
 * Hvem der bad om at der blev skrevet til bunden.
 *
 * Kun til sporing og test: viewport'en skriver ens uanset hvem der meldte.
 * Det er intent'en — ikke kalderen — der afgør OM der må skrives. Det er hele
 * pointen: før skrev otte steder i follow-stien til `scrollTop`, hver med sin
 * egen opfattelse af hvem der bestemte (målt 29/9-2026: ChatView ×4,
 * CodeView ×2, useFastholdBund, usePinVedStart).
 *
 * `indhold`, `resize` og `ny-besked` er VÆKST-meldinger: de holdes tilbage mens
 * et læser-input er uafregnet (se `afventendeRef`). `pin-start`, `ny-session` og
 * `til-bund` er eksplicitte ønsker om bunden og rydder den afventende afregning.
 */
export type ScrollIntent =
  | 'soegeresultat'
  | 'pin-start'   // dit eget svar begynder
  | 'ny-session'  // sessionen blev skiftet
  | 'ny-besked'   // besked-antallet ændrede sig
  | 'indhold'     // indholdet voksede uden at nogen React-tilstand ændrede sig
  | 'resize'      // containeren skiftede højde
  | 'til-bund'    // brugeren trykkede på til-bund-pilen

export interface ChatScroll {
  /** Kun ved lokal afsendelse, før den optimistiske række monteres. */
  sent: (session: string, id: string) => void
  /** Læserens sandhed: står brugeren i bunden? */
  atBottom: boolean
  /** Beskeder der er kommet til mens brugeren ikke stod i bunden. */
  unread: number
  /** Sæt på scroll-containeren. Den ENESTE der flytter follow-ejerskabet. */
  onScroll: () => void
  /** Callback-ref til scroll-containeren — se noten i kroppen. */
  containerRef: (node: HTMLElement | null) => void
  /** Meld intent. Skriver kun når intent'en må følge bunden. */
  melder: (kind: ScrollIntent) => void
}

/**
 * Én scroll-koordinator for chat- og code-viewet.
 *
 * Bjørn 29/9-2026: «Du bestemmer hvordan du vil gribe den … gør det rigtigt.»
 * Kontrakten står i `docs/superpowers/specs/2026-09-29-desk-chatview-komplethed-design.md`
 * (punkt 1a og 1b(a)) og er DSH's: **præcis én controller skriver til DOM'en. De
 * øvrige melder intent.** Læseren ejer `atBottom`; viewport'en udfører den
 * clamped skrivning. Alt andet — interval, resize, ny besked, stream-start —
 * kalder `melder` i stedet for at skrive selv.
 *
 * ## Afregningen (1b(a), målt mod DSH 29/9-2026)
 *
 * Den vigtigste del er ikke HVOR tærsklen ligger, men HVORNÅR den bruges. DSH's
 * regel, ordret fra deres README og bekræftet i `ChatReading.onScroll`:
 *
 * > *«reader input that reaches the exact floor, update follow ownership
 * > immediately … Other reader movement remains pending until the sampling
 * > interval or `scrollend`, even inside the follow threshold, so layout growth
 * > cannot erase small scroll gestures.»*
 *
 * Oversat til kode: rører læseren hjulet og lander IKKE på gulvet, ændres
 * ejerskabet ikke med det samme. Der armes en timer på
 * `SCROLL_SAMPLE_INTERVAL_MS`, og i mellemtiden rører hverken vækst eller resize
 * ved ruden — ellers ville netop det layout-vækst, der kommer mens man ruller,
 * kunne spise bevægelsen og trække én tilbage til bunden. Beslutningen falder
 * bagefter, på den FRISKE geometri: `gulv - top <= FOELG_TAERSKEL_PX`.
 *
 * Før 29/9-2026 blev beslutningen taget straks, i `onScroll`, med 120 px
 * tærskel. Det er den fejl Bjørn har mærket: en lille scroll-bevægelse blev
 * afvist som «ikke i bunden» eller accepteret som «i bunden» på et tidspunkt hvor
 * layoutet endnu ikke havde sat sig.
 *
 * ## De tre net der stadig er hers
 *
 * - **Interval-nettet** (17/9-2026, før `useFastholdBund`): et svar kan lande ad
 *   en vej hvor hverken `stream.blocks`, `followState.blocks` eller antallet af
 *   beskeder ændrer sig — fx serverens gemte besked der ERSTATTER en linje, så
 *   antallet står stille. ResizeObserveren ser det heller ikke: den kigger på
 *   containeren, og DEN ændrer ikke højde når dens indhold vokser. Derfor et
 *   lille interval, og kun mens der arbejdes.
 * - **ResizeObserveren**: takeover-banneret og liveness-indikatoren sidder
 *   UDENFOR scroll-containeren, så når de dukker op krymper `.transcript` og
 *   nederste besked falder under folden.
 * - **Pin ved start** (Claude Desktops pin, §10): dit eget svar begynder → til
 *   bund og bliv der. Før `usePinVedStart`, der blev kaldt fra BEGGE views med
 *   samme callback — ét hook-instans der meldte til to forskellige ejere.
 *
 * `arbejder` er dit EGET svar (pin-ved-start); `aktiv` er alt arbejde, også et
 * cross-device run (nettet). De to var før forskellige parametre til to hooks,
 * og forskellen er reel: pin-ved-start må kun fyre på dit eget svar, mens
 * nettet skal holde uanset hvor indholdet kommer fra.
 */
export function useChatScroll(
  ref: RefObject<HTMLElement | null>,
  { arbejder, aktiv, pacer = false, glid = false, session }: {
    arbejder: boolean; aktiv: boolean; pacer?: boolean; glid?: boolean; session?: string | null
  },
): ChatScroll {
  const [atBottom, setAtBottom] = useState(true)
  const [unread, setUnread] = useState(0)
  const [container, setContainer] = useState<HTMLElement | null>(null)
  const pending = useRef<{ session: string; id: string } | null>(null)
  const space = useRef<ReturnType<typeof sentSpace> | null>(null)
  const sent = useCallback((session: string, id: string) => { pending.current = { session, id } }, [])

  // Sandheden om bunden holdes i en ref ved siden af staten. `melder` kaldes fra
  // effekter og intervaller, hvor staten fra denne render allerede kan være
  // forældet — en ref læses frisk. Staten er til tegningen, ref'en til beslutningen.
  const foelgerRef = useRef(true)

  // Positionen ved sidste levering. DSH's standard-tilskrivning er netop denne
  // sammenligning (`sample(metrics, movedByReader = |top - sampledTop| > .5)`):
  // flyttede positionen sig ikke, var det ikke læseren.
  const sampletTopRef = useRef<number | undefined>(undefined)

  // Læserens input der endnu ikke er afregnet. Sand mens der ventes på
  // `scrollend` eller på sample-intervallet — og imens rører intet andet ruden.
  const afventendeRef = useRef(false)
  const sampleTimerRef = useRef<number | null>(null)

  // Hvor meget containerens HØJDE er ændret siden læseren sidst rørte ruden
  // (positiv = den er blevet lavere). Se `afregn`: et krympende viewport hæver
  // gulvet uden at læseren har flyttet sig, så uden dette tal måler tærsklen
  // composerens vækst som en læserbevægelse.
  const viewportDeltaRef = useRef(0)

  /** Én geometrilæsning. Gulvet er den største scrollTop browseren tillader. */
  const maal = useCallback(() => {
    const el = ref.current
    if (!el) return null
    const firstLine = space.current?.measure()
    return { el, top: el.scrollTop, gulv: el.scrollHeight - el.clientHeight, firstLine }
  }, [ref])

  // ── Den ENESTE skriver ────────────────────────────────────────────────────
  // Alt andet i denne fil — og begge views — melder intent. Skrivningen sker her
  // og ingen andre steder, så «hvem bestemmer over rullen» har ét svar.
  const skrivTilBund = useCallback(() => {
    const m = maal()
    if (!m) return
    // Kun hvis den faktisk er rykket. En tildeling der ikke ændrer noget udløser
    // stadig et scroll-event, og det ville nulstille brugerens «jeg har scrollet
    // op» hvert kvarte sekund — ruden ville «stjæle» scrollen tilbage.
    if (m.top !== m.gulv) {
      m.el.scrollTop = m.el.scrollHeight
      // Browseren clamper skrivningen til gulvet. Vi noterer den VIRKELIGE
      // position, så den levering vores egen skrivning udløser ikke bagefter
      // læses som en læserbevægelse.
      sampletTopRef.current = m.el.scrollTop
    }
    // Vi står nu på gulvet — den akkumulerede viewport-ændring er afregnet.
    viewportDeltaRef.current = 0
  }, [maal])

  // Er den glidende løkke i gang, ejer den bevægelsen mod gulvet: vækst-meldinger
  // og «levering uden læserbevægelse» skal ikke springe forbi den.
  const glidRef = useRef(false)
  // Den igangværende pin-glidning (rAF-id). Mens den kører, ejer den bevægelsen — følge-løkken holder sig tilbage.
  const pinGlidRef = useRef<number | null>(null)

  /** Ét glid-skridt. Sand hvis der stadig er vej igen. */
  const glidSkridt = useCallback((dtMs: number) => {
    const m = maal()
    if (!m) return false
    const rest = m.gulv - m.top
    if (rest <= 0.5) {
      if (rest > 0) { m.el.scrollTop = m.el.scrollHeight; sampletTopRef.current = m.el.scrollTop }
      return false
    }
    if (rest > GLID_MAKS_PX) {
      m.el.scrollTop = m.el.scrollHeight
    } else {
      const k = 1 - Math.exp(-dtMs / GLID_TIDSKONSTANT_MS)
      m.el.scrollTop = m.top + Math.max(1, rest * k)
    }
    sampletTopRef.current = m.el.scrollTop
    return true
  }, [maal])

  /** Drop en afventende afregning uden at lade den falde. */
  const afbrydAfventende = useCallback(() => {
    afventendeRef.current = false
    if (sampleTimerRef.current !== null) {
      clearTimeout(sampleTimerRef.current)
      sampleTimerRef.current = null
    }
  }, [])

  /**
   * NU falder beslutningen — DSH's `ScrollFollow.sample`.
   *
   * Den måler på ny, for det er hele pointen: den geometri der gjaldt da
   * læseren rørte hjulet, kan være invalidéret af layout-vækst i mellemtiden.
   */
  const afregn = useCallback(() => {
    if (!afventendeRef.current) return
    afbrydAfventende()
    const m = maal()
    if (!m) return
    sampletTopRef.current = m.top
    // Tærsklen måles på den geometri der gjaldt da læseren flyttede sig. Er
    // viewportet krympet siden (composeren voksede), er gulvet hævet med samme
    // antal px UDEN at læseren har flyttet sig. Uden korrektionen læses den
    // vækst som «læseren forlod bunden» — og det er præcis den beslutning der
    // får chatview til at hoppe ved 3. linje i composeren.
    //
    // ── TOLERANCE ER IKKE EN TILLADELSE (målt 20/10-2026) ──────────────────
    //
    // `FOELG_TAERSKEL_PX` blev brugt til to ting på én gang: at afgøre om
    // læseren er «ved bunden» (UI), og om rullen må flyttes (ejerskab). Det
    // gjorde tolerancen til et snap: Bjørn målte i den kørende PWA at et
    // hjultrin på 4–25 px blev smidt tilbage til bunden, mens 26 px blev
    // stående — grænsen lå præcis på tærsklen. En læser der bevidst flyttede
    // sig 12 px op blev altså hentet tilbage.
    //
    // Nu er de to ting skilt: EJERSKABET kræver at man faktisk står på gulvet
    // (1 px margin for subpixel), mens VISNINGEN beholder tolerancen — så
    // composerens vækst stadig ikke flimrer `atBottom`, og testen der holder
    // DSH's tal fast består uændret.
    const afstand = m.gulv - viewportDeltaRef.current - m.top
    const paaGulvet = afstand <= 1
    const vedBunden = afstand <= FOELG_TAERSKEL_PX
    viewportDeltaRef.current = 0
    foelgerRef.current = paaGulvet
    setAtBottom(vedBunden)
    if (vedBunden) setUnread(0)
    if (paaGulvet) {
      // Beslutningen skal gælde NU — ikke først når interval-nettet rammer sin
      // næste tick op til 250 ms senere. Det er den forsinkelse der ses som et hop.
      //
      // Gaten er `paaGulvet`, ikke `vedBunden` (rettet 20/10-2026 efter CI):
      // skrev vi på tolerancen, blev et hjultrin på 12 px hentet tilbage til
      // bunden — præcis den snap commit-beskeden lovede var væk. Den ligger
      // stadig her for composer-tilfældet: krymper viewportet, hæves gulvet
      // uden at læseren flyttede sig, og `viewportDeltaRef` gør afstanden 0 —
      // så står vi på gulvet og skal følge det med det samme.
      skrivTilBund()
    }
  }, [afbrydAfventende, maal, skrivTilBund])

  /** Bunden er ønsket: følg den, bliv der, og ryd en ældre afventende afregning. */
  const foelgNu = useCallback(() => {
    afbrydAfventende()
    foelgerRef.current = true
    setAtBottom(true)
    setUnread(0)
    skrivTilBund()
  }, [afbrydAfventende, skrivTilBund])

  const stopPinGlid = useCallback(() => {
    if (pinGlidRef.current !== null) { cancelAnimationFrame(pinGlidRef.current); pinGlidRef.current = null }
  }, [])
  useEffect(() => stopPinGlid, [stopPinGlid])

  /** Som `foelgNu`, men glidende: ease-out cubic mod det FRISKE gulv hvert billede (indholdet vokser jo mens vi glider). */
  const glidTilBund = useCallback((localSend = false) => {
    stopPinGlid()
    afbrydAfventende()
    foelgerRef.current = true
    setAtBottom(true)
    setUnread(0)
    const m = maal()
    if (!m) return
    // Tastaturet eller skrivefeltet kan allerede have flyttet ruden, mens
    // scroll-eventet stadig venter. Mål fra afsendelsen, så kun en NY
    // bevægelse kan afbryde glidet før første animationsbillede.
    if (localSend) sampletTopRef.current = m.top
    const target = (pos: typeof m) => localSend ? pos.firstLine ?? pos.gulv : pos.gulv
    const finish = (pos: typeof m) => {
      if (localSend && pos.firstLine !== undefined && pos.firstLine < pos.gulv) {
        pos.el.scrollTop = pos.firstLine
        sampletTopRef.current = pos.el.scrollTop
        foelgerRef.current = false
        setAtBottom(false)
      } else skrivTilBund()
    }
    const afstand = target(m) - m.top
    if (afstand <= 1 || afstand > PIN_GLID_MAKS_PX || typeof requestAnimationFrame === 'undefined'
      || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) { finish(m); return }
    const fra = m.top
    const varighed = pinGlidVarighed(afstand)
    let start: number | undefined
    const tik = (nu: number) => {
      if (start === undefined) start = nu
      const t = Math.min(1, (nu - start) / varighed)
      const mm = maal()
      if (!mm) { pinGlidRef.current = null; return }
      mm.el.scrollTop = fra + (target(mm) - fra) * (1 - Math.pow(1 - t, 3))
      sampletTopRef.current = mm.el.scrollTop
      if (t < 1) pinGlidRef.current = requestAnimationFrame(tik)
      else { pinGlidRef.current = null; finish(mm) }
    }
    pinGlidRef.current = requestAnimationFrame(tik)
  }, [afbrydAfventende, maal, skrivTilBund, stopPinGlid])

  useLayoutEffect(() => () => {
    stopPinGlid()
    space.current?.dispose()
    space.current = null
  }, [session, stopPinGlid])

  useLayoutEffect(() => {
    const request = pending.current
    const el = ref.current
    if (!request || !el || request.session !== session) return
    const row = Array.from(el.querySelectorAll<HTMLElement>(':scope > [data-user-row]'))
      .find(node => node.dataset.railId === request.id)
    const end = el.querySelector<HTMLElement>(':scope > .bund-anker')
    if (!row || !end) return
    pending.current = null
    space.current?.dispose()
    space.current = sentSpace(el, row, end)
    glidTilBund(true)
  })

  const melder = useCallback((kind: ScrollIntent) => {
    if (pinGlidRef.current !== null && (kind === 'ny-besked' || kind === 'resize' || kind === 'indhold')) return
    switch (kind) {
      case 'pin-start':
      case 'til-bund':
        // Eksplicitte ønsker om bunden. DSH: «Submitting transcript input or
        // steering immediately restores tail following and clears an older
        // pending reader sample.» Med `glid` glider vi derhen; ellers som før.
        if (glid) glidTilBund(); else foelgNu()
        break
      case 'soegeresultat':
        stopPinGlid()
        afbrydAfventende()
        foelgerRef.current = false
        setAtBottom(false)
        break
      case 'ny-session':
        if (space.current) break // første lokale besked i tom samtale
        // En ny samtale springer — der er intet at glide FRA.
        stopPinGlid()
        foelgNu()
        break
      case 'ny-besked':
        // Er der et uafregnet læser-input, ved vi endnu ikke om vi følger. Vi
        // lader ruden stå og tæller beskeden som ulæst; afregningen retter det
        // inden for 500 ms hvis læseren viste sig at være i bunden.
        if (afventendeRef.current) {
          setUnread((u) => u + 1)
          return
        }
        if (foelgerRef.current) {
          setUnread(0)
          skrivTilBund()
        } else {
          setUnread((u) => u + 1)
        }
        break
      case 'indhold':
      case 'resize':
        // Vækst. Mens et læser-input er uafregnet rører vi INTET — det er dét
        // der gør at layout-vækst ikke kan spise en lille scroll-bevægelse.
        if (afventendeRef.current) return
        if (kind === 'indhold' && glidRef.current) break
        if (foelgerRef.current) skrivTilBund()
        break
    }
  }, [foelgNu, skrivTilBund, glid, glidTilBund, stopPinGlid, afbrydAfventende])

  // ── Læseren ───────────────────────────────────────────────────────────────
  // Den ENESTE der flytter follow-ejerskabet — og den flytter det ikke straks.
  const onScroll = useCallback(() => {
    const m = maal()
    if (!m) return
    const foer = sampletTopRef.current
    // Første levering efter mount sætter kun grundlinjen. `containerRef` sætter
    // den allerede ved attach; kommer der en alligevel, er den ikke til at
    // tilskrive, og så er det sikre svar ikke at afgøre noget.
    const flyttet = foer === undefined ? false : Math.abs(m.top - foer) > BEVAEGELSE_EPS
    sampletTopRef.current = m.top
    if (flyttet) stopPinGlid()

    if (!flyttet) {
      // Levering uden læserbevægelse: vores egen skrivning, eller browseren der
      // flyttede os. Følger vi, holdes gulvet — der er intet at afgøre.
      if (foelgerRef.current && !glidRef.current && pinGlidRef.current === null) skrivTilBund()
      return
    }

    // Læseren har flyttet sig: viewport-ændringer måles herfra, ikke fra før.
    //
    // MÅLT 31/10-2026 i ægte Chromium 130 (side-9ac73a90fe): ved composer-VÆKST
    // fyrer der intet scroll-event, og `scrollTop` står stille (1801 mens gulvet
    // hæves til 1849) — så denne gren nås slet ikke af den vej. Ved composer-
    // KRYMPNING fyrer ét event, og rullen ender på gulvet, hvor `onScroll`
    // rammer `m.top >= m.gulv` og følger med det samme. Der er altså ingen
    // bevægelse at attribuere forkert, og en undtagelse her ville være død kode.
    viewportDeltaRef.current = 0

    if (m.top >= m.gulv) {
      // Læseren ramte PRÆCIS gulvet. Ingen tvivl at vente på.
      foelgNu()
      return
    }

    // Al anden læserbevægelse er afventende — også inden for tærsklen.
    //
    // Timeren GEN-ARMES ved fortsat bevægelse (målt 20/10-2026). Før blev den
    // kun arméet én gang, så de 500 ms fyrede MIDT i en vedvarende gestus og
    // besluttede på et tidspunkt hvor læseren stadig flyttede sig. Det er
    // derfor Bjørn kun kunne forlade bunden ved at scrolle langt i ét træk:
    // en hurtig fling var ude over tærsklen før afregningen faldt, en langsom
    // bevægelse var det ikke.
    if (sampleTimerRef.current !== null) {
      clearTimeout(sampleTimerRef.current)
    }
    afventendeRef.current = true
    sampleTimerRef.current = window.setTimeout(afregn, SCROLL_SAMPLE_INTERVAL_MS)
  }, [afregn, foelgNu, maal, skrivTilBund, stopPinGlid])

  // ── Pin ved overgangen til «arbejder» ─────────────────────────────────────
  // Kun ved OVERGANGEN — ikke hver gang der kommer indhold. Har man scrollet op
  // mens svaret kører, respekteres det (nettet nedenfor holder kun når man ER i bund).
  const foerArbejdede = useRef(arbejder)
  // Overgangen aktiv → ikke-aktiv. Bruges af efterslæbet nedenfor.
  const foerAktiv = useRef(aktiv)
  useEffect(() => {
    const startede = arbejder && !foerArbejdede.current
    foerArbejdede.current = arbejder
    // Chat og Code melder egne afsendelser. En wakeup er ikke et nyt send.
    if (startede && session === undefined) melder('pin-start')
  }, [arbejder, melder, session])

  // ── Interval-nettet ───────────────────────────────────────────────────────
  // Målt i Chromium 29/9-2026 med 20 indholdsvækster på ~1 sekund: med
  // `.bund-anker` gav nettet 0 scrollTop-skrivninger og browseren 20 native
  // scroll-events; uden anker gav fallbacken 4 skrivninger/4 events på 1,4 s.
  // At fjerne intervallet sparer altså ingen skrivninger når CSS virker, men
  // mister dækningen for erstattede beskeder og autonome refreshes ovenfor.
  // `pacer` er den fase hvor svaret er FÆRDIG-genereret men stadig skrives ud
  // på skærmen. Den ligger efter `aktiv` er blevet false, og det var fejlen
  // målt 25/10-2026: nettet stoppede i samme øjeblik serveren meldte `done`,
  // mens paceren fortsatte med at tilføje tekst i flere sekunder. I desk holdt
  // `overflow-anchor` bunden alligevel; i PWA'en gjorde den ikke, og teksten
  // rullede ned bag composeren. Netttet skal holde så længe INDHOLDET kan
  // vokse — ikke så længe serveren arbejder.
  const aktivNu = aktiv || pacer
  useEffect(() => {
    if (!aktivNu) return
    // Beslutningen om der MÅ følges ligger i `melder` — ikke her. Intervallet
    // melder bare; kører det mens man er scrollet op, sker der ingenting. To
    // værn om samme sag ville gøre det umuligt at mutationsprøve hvilket af dem
    // der bærer beskyttelsen.
    melder('indhold')
    const id = setInterval(() => melder('indhold'), PIN_INTERVAL_MS)
    return () => clearInterval(id)
  }, [aktivNu, melder])

  // ── Glidende følger ───────────────────────────────────────────────────────
  // Se GLID_*-konstanterne. Løkken rører kun ruden mens ejerskabet er hos følgeren
  // og ingen læser-afregning venter; en læser der ruller væk stopper den ved næste
  // frame fordi `foelgerRef` falder.
  const [glidSlut, setGlidSlut] = useState(0)
  useEffect(() => {
    if (!glid || !container || typeof requestAnimationFrame === 'undefined') return
    if (!aktivNu && glidSlut === 0) return
    let raf = 0
    // dt tages fra rAF's eget tidsstempel; eftersløbets slutning styres af en timer (testbar med fake timers).
    let sidste: number | undefined
    let slut = false
    const slutTimer = aktivNu ? undefined : window.setTimeout(() => { slut = true }, GLID_EFTERSLAEB_MS)
    glidRef.current = true
    container.setAttribute('data-glid', '')
    const tik = (nu: number) => {
      if (sidste === undefined) sidste = nu
      const dt = Math.min(64, Math.max(1, nu - sidste))
      sidste = nu
      if (foelgerRef.current && !afventendeRef.current && pinGlidRef.current === null) glidSkridt(dt)
      if (!slut) raf = requestAnimationFrame(tik)
      else { glidRef.current = false; container.removeAttribute('data-glid'); setGlidSlut(0) }
    }
    raf = requestAnimationFrame(tik)
    return () => {
      cancelAnimationFrame(raf)
      if (slutTimer !== undefined) clearTimeout(slutTimer)
      glidRef.current = false
      container.removeAttribute('data-glid')
    }
  }, [glid, container, aktivNu, glidSlut, glidSkridt])
  useEffect(() => { if (!aktivNu) setGlidSlut((n) => n || 1) }, [aktivNu])

  // ── Efterslæb: den sidste vækst EFTER arbejdet slutter ────────────────────
  // Bjørn 25/10-2026: «i web buildt … køre streamen ned bag composer og slutter,
  // så skal man selv scrolle ned for at se svaret. I desk sker det ikke.»
  //
  // Årsagen er ikke layoutet. Begge builds deler CSS og DOM, og højde-kæden er
  // intakt i begge (.chatview → .transcript-wrap → .transcript, alle med
  // `min-height: 0`). Forskellen er HVEM der holder bunden efter kørslen:
  //
  // Interval-nettet ovenfor stopper i samme øjeblik `aktiv` bliver false — det
  // er kontrakten, og den er testet. Derefter er bund-forankringen det eneste
  // der holder ruden nede: `overflow-anchor: auto` på `.bund-anker`. Den
  // egenskab findes KUN i Chromium. Desk ER Chromium (Electron); PWA'en kører i
  // Safari eller Firefox, hvor reglen ignoreres. Dér flytter den afsluttende
  // vækst — pacingen der færdiggør svaret, kilder og knapper der dukker op, den
  // gemte besked der erstatter den levende række — ruden op, og bunden bliver
  // stående under folden.
  //
  // Rettelsen er IKKE at lade intervallet køre videre: så ville et svar holde
  // rullen fanget i al evighed. Det er et afgrænset efterslæb på tre
  // tidspunkter — nok til at pacing og efterfølgende layout har sat sig, kort
  // nok til ikke at føles som en låst rude.
  //
  // Gaten er EJERSKABET, ikke geometrien: `melder('indhold')` skriver kun når
  // `foelgerRef` er sand, og den ref sættes af `onScroll`/`afregn` — dvs. af
  // læseren selv. En målt gulv-afstand her ville være både overflødig og
  // forkert: er der gået 240 ms siden sidste pin (interval-nettets kadence), står
  // læseren teknisk set over gulvet uden at have rørt hjulet, og så ville
  // efterslæbet nægte at følge præcis den afslutning vi retter.
  useEffect(() => {
    const sluttede = foerAktiv.current && !aktivNu
    foerAktiv.current = aktivNu
    if (!sluttede) return
    const ids = EFTERSLAEB_MS.map((ms) => window.setTimeout(() => melder('indhold'), ms))
    return () => { for (const id of ids) clearTimeout(id) }
  }, [aktivNu, melder])

  // ── Afregning ved browserens scrollend ────────────────────────────────────
  // Uden den ville et lille hjul-trin først blive afregnet efter op til 500 ms.
  // `scrollend` er i Chromium, og desk-klienten ER Chromium (Electron).
  useEffect(() => {
    if (!container) return
    const slut = () => afregn()
    container.addEventListener('scrollend', slut)
    return () => container.removeEventListener('scrollend', slut)
  }, [container, afregn])

  // ── Containerens højde ────────────────────────────────────────────────────
  // Nettet ovenfor fanger højdeændringer først ved næste tick; ResizeObserveren
  // fanger ALLE layout-ændringer generisk og straks, uanset årsag.
  useEffect(() => {
    if (!container || typeof ResizeObserver === 'undefined') return
    // Første callback er grundlinjen; derefter er hvert hop i højden en
    // VIEWPORT-ændring — fx composeren der vokser når man skriver. Den hæver
    // gulvet uden at indholdet er blevet større, så den skal bogføres for sig
    // (se `afregn`) og ikke blandes sammen med indholdsvækst.
    let forrigeHoejde: number | undefined
    const ro = new ResizeObserver(() => {
      const hoejde = container.clientHeight
      if (forrigeHoejde !== undefined && hoejde !== forrigeHoejde) {
        viewportDeltaRef.current += forrigeHoejde - hoejde
      }
      forrigeHoejde = hoejde
      melder('resize')
    })
    ro.observe(container)
    return () => ro.disconnect()
  }, [container, melder])

  // Transcripten er BETINGET monteret: tom-samtale-grenen i begge views
  // returnerer før den findes. En RefObject kan ikke fortælle os hvornår den
  // fyldes, så `ResizeObserver`-effekten ville skulle gætte på en tilfældig
  // anden afhængighed (som ChatView gjorde med `[atBottom]` — observeren blev
  // aldrig oprettet hvis atBottom ikke tilfældigt skiftede efter mount).
  // Callback-ref'en sætter den DELTE RefObject — `MessageRail` og `StickyPrompt`
  // læser den — giver effekterne et ægte signal, og lægger grundlinjen for
  // læser-tilskrivningen.
  const containerRef = useCallback((node: HTMLElement | null) => {
    ref.current = node
    sampletTopRef.current = node ? node.scrollTop : undefined
    setContainer(node)
  }, [ref])

  return { atBottom, unread, onScroll, containerRef, melder, sent }
}
