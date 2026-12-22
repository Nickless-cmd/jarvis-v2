/** Toaster fra notifikations-feeden (Bjørn 7/10-2026).
 *
 * BAGGRUND. Indtil nu var det eneste der indikerede en ny notifikation at
 * klokken i sidebaren rystede — og prikken lyste. Det er diskret, men det
 * betyder ogsaa at man skal KOLLE PAA KLOKKEN for at se hvad der skete, og
 * man opdager det kun hvis man tilfaeldigvis kigger derhen.
 *
 * DETTE er det manglende led: en toast der glider ind, viser posten, og
 * lader brugeren AABNE den eller AFVISE den — og som forsvinder af sig selv
 * hvis man ikke goer noget. Klokken og prikken bliver uaendret; toasten
 * laegger sig ovenpaa som et engangs-varsel.
 *
 * HVORFOR DET ER BILLIGT. Klokken henter ALLEREDE hele listen
 * (`hentNotifikationer`) og bruger den kun til tallet og ringningen.
 * Felterne er der (`titel`, `tekst`, `slags`, `kan_afgoere`), og
 * handlingerne findes: `afgoerNotifikation`, `setNotifikation`,
 * `markNotificationsRead`. Ingen ny server-kode.
 *
 * HVORFOR `run_done` GODT MAA VISES HER — og ikke i klokken.
 * Klokken springer bevidst `run_done` over: maalt 4/10-2026 laa der 1152
 * aabne, og en klokke der altid ringer, ringer aldrig. En toast er noget
 * andet — den viser noget ÉN gang og forsvinder. Det er hele forskellen
 * mellem et badge og et felt, og derfor filtrerer denne komponent IKKE
 * `run_done` fra.
 *
 * BASELINE. Foerste hentning saetter baseline og viser INGEN toasts. Uden
 * det ville et opstart med 40 aabne poster give 40 toasts i traek. Derefter
 * er det kun id'er vi ikke har set foer der giver en toast.
 */
import { useCallback, useContext, useEffect, useRef, useState } from 'react'
import {
  AtSign, Bell, CircleAlert, CircleCheck, Flag, Key, MessageCircle,
  Package, Radar, ShieldAlert, ShieldX, X,
} from 'lucide-react'
import type { ApiConfig } from '../../lib/api'
import { openEventSocket } from '../../lib/api'
import {
  afgoerNotifikation, hentNotifikationer, setNotifikation, type Notifikation,
} from '../../lib/notifikationerApi'
import { getKontraktFeed, ventendeGodkendelser, type FeedCard } from '../../lib/agentContractApi'
import { AgentFeedCardBody, agentKortIkon } from './AgentFeedCard'
// maaPolle er ikke laengere brugt her (2/11-2026): toastens poll skal ikke
// gennem ro-loftet — se kommentaren ved `hent` nedenfor.
import { markNotificationsRead } from '../../lib/notificationAttention'
import { spilToastKlang } from '../../lib/toastLyd'
import { updatesBridge } from '../../lib/updatesBridge'
import { SessionContext } from '../../contexts/SessionContext'
import { beregnNotifBund } from './notifAnker'

/** Samme mapping som NotifikationsFeed — en post skal se ens ud i listen og
 *  i toasten. Ukendte slags faar klokken, saa en ny router-slags aldrig
 *  ender med et tomt felt. */
const IKON: Record<string, typeof Bell> = {
  approval: ShieldAlert, question: ShieldAlert,
  run_failed: CircleAlert, run_done: CircleCheck,
  release: Package,
  reach_out: MessageCircle,
  central_flag: Flag,
  membrane_breach: ShieldX,
  infra_security: Radar,
  keymaker_key_earned: Key,
  moltbook_mention: AtSign,
  // Forslag (prop-xxxxxx) — samme ikon som godkendelser: begge venter paa et
  // ja/nej fra Bjoern. (2/11-2026: forslag havde ingen flade overhovedet.)
  proposal: ShieldAlert,
}

/** Tonen pr. slags — fejl skal lyde som fejl, ikke som «alt er fint». */
const TONE: Record<string, 'fejl' | 'ok' | 'neutral'> = {
  run_failed: 'fejl', membrane_breach: 'fejl', infra_security: 'fejl',
  run_done: 'ok', release: 'ok', keymaker_key_earned: 'ok',
}

function toastTone(post: Notifikation): 'fejl' | 'ok' | 'neutral' {
  if (post.slags === 'release' && post.data?.phase === 'failed') return 'fejl'
  return TONE[post.slags] ?? 'neutral'
}

/** Hvor laenge en toast lever, og hvor mange der maa staa paa skaermen. */
export const LEVETID_MS = 7000
/** Antal felter der maa være SYNLIGE samtidig. Resten venter i kø (28/10-2026). */
export const MAKS_SYNLIGE = 2
/** Loft for køen — kun saa en fejlende kilde ikke kan æde hukommelsen. */
export const MAKS_KOE = 50

/** Geometrien ankeret regnes ud fra — SPEJLET af CSS'en, ikke en smagssag.
 *
 *  `.notif-toast` er 268 px bred med `max-width: calc(100vw - 44px)`, og
 *  `.notif-toast-lag` staar `right: 22px; bottom: var(--notif-bund, 14px)`.
 *  Ændrer man et af de tal i CSS'en uden at ændre det her, regner
 *  overlap-detektionen forkert — og fejlen er usynlig, fordi den kun viser sig
 *  paa skaermbredder hvor toasten lige netop rører skrivefeltet.
 *  notifAnker.test.ts holder regnestykket; tokens.test.ts holder CSS'en. */
export const TOAST_BREDDE = 268
export const TOAST_HOEJRE_MARGIN = 22
export const TOAST_BUND_GULV = 14

/** Hvad en toast kan bære: en notifikations-post — eller et agent-kort der
 *  VENTER paa et svar.
 *
 *  HVORFOR TO SLAGS (14/10-2026). Agent-approvals har ingen krog ind i
 *  notifikations-lageret. `afstem_godkendelser` foeder TOOL-approvals som
 *  notifikations-raekker, men agent-approvals lever i `agent_approvals` og naar
 *  kun fladerne gennem kontrakt-feedet (`/agents/contract/feed`).
 *  `NotifikationsFeed` henter derfor TO feeds og samler dem — toasten hentede
 *  kun ét, og derfor kunne en agent-godkendelse ALDRIG vise sig her.
 *
 *  Det var den anden halvdel af Bjørns klage: kortet over composeren loeste den
 *  flade man staar paa; kom posten mens man var et andet sted, fik man en toast
 *  uden knapper. Denne type er hvad der lukker det hul.
 */
type ToastPost =
  | { kind: 'notif'; nogle: string; post: Notifikation }
  | { kind: 'agent'; nogle: string; card: FeedCard }

function toastNoegle(post: Notifikation): string {
  const phase = post.slags === 'release' ? post.data?.phase : undefined
  return phase ? `${post.id}:${phase}` : post.id
}

export function NotifikationsToast({ config, onAabenSession }: {
  config: ApiConfig | null
  /** Kaldes naar brugeren trykker «Aabn». Session-id kan vaere null. */
  onAabenSession?: (sessionId: string | null) => void
}) {
  const [koe, setKoe] = useState<ToastPost[]>([])
  const [synlig, setSynlig] = useState(() => document.visibilityState !== 'hidden')
  // Ankeret maales fra den FAKTISKE skriveflade (28/10-2026). Maalt i en
  // koerende browser: `bottom: 96px` var et fast tal, og stakken paa tre
  // felter toppede 262px oppe ved 1080px hoejde — den saas som «under
  // midten». `null` = vi har ikke maalt endnu, og CSS'ens fallback (14px)
  // gaelder, saa der aldrig staar et felt uden for skaermen.
  const [notifBund, setNotifBund] = useState<number | null>(null)
  const apiBaseUrl = config?.apiBaseUrl ?? ''
  const authToken = config?.authToken ?? null

  // `null` = vi har ikke sat baseline endnu. Foerste svar saetter den og
  // viser intet; derefter er forskellen mod dette saet de nye poster.
  const kendte = useRef<Set<string> | null>(null)
  // Samme baseline for agent-approvals — men noeglen er `approval_id`, for de
  // har ingen notifikations-id. Egen version-taeller: de to kilder hentes i
  // samme rytme, og delte de én, ville den ene annullere den andens svar.
  const kendteAgent = useRef<Set<string> | null>(null)
  const alive = useRef(true)
  const requestVersion = useRef(0)
  const kontraktVersion = useRef(0)

  // `hentNu` gaar UDEN OM ro-loftet (`maaPolle`). Det er ikke en detalje:
  // klokken har haft samme skel siden 20/9, og uden det her er toasten den
  // eneste kanal der bliver slugt af ro-mekanismen.
  //
  // Maalt 8/10-2026: Bjørn hørte klokken ringe hver gang, men toasten kom kun
  // «en sjælden gang imellem». Aarsagen er praecis denne: begge komponenter
  // henter den SAMME liste, men naar WS-signalet «notifikation.ny» lander,
  // kalder klokken `hentNu` (altid igennem) mens toasten kaldte `hent` — som
  // foerst spoerger `maaPolle('notifikationer', 8000)`. Er der gaaet under
  // otte sekunder siden SIDSTE poll (klokken og toasten deler noeglen!), svarer
  // den nej, og toasten springer den nye post over. Klokken ringer altsaa,
  // lyden kommer — og toasten udebliver. Naar ro-faktoren saa gaar i gang
  // (8x efter tre minutter uden livstegn), bliver vinduet endnu bredere.
  //
  // En haendelse ER signalet. Den maa ikke sluges af et ro-loft — det er
  // samme regel som klokkens WS-lytter foelger.
  //
  // ── OG DEN ANDEN HALVDEL (maalt 8/10-2026, samme dag) ──────────────────
  // Ro-loftet var kun den ENE aarsag. Den anden laa i SERVEREN: `feed()`
  // filtrerer `run_done` fra naar posten hoerer til den AKTIVE samtale
  // (`?aktiv=`), og desk sendte altid sit eget sessions-id. Maalt mod den
  // koerende server: 1705 aabne uden filter, 1160 med — **545 poster blev
  // skjult**, og `run_done` er langt den mest almindelige toast.
  //
  // Filtreringen er der med vilje (Bjoern 26/9-2026: «den skal ikk vise svar
  // for den aktive session»), og den hoerer i FEEDET og i KLOKKEN: de viser
  // «hvad venter paa dig lige nu», og et svar man har foran sig venter ikke.
  // En TOAST er noget andet — den er et engangs-varsel om at noget skete, og
  // den forsvinder af sig selv. At skjule den fordi man tilfaeldigvis sidder i
  // den samtale svaret kom fra, er at fjerne netop det oejebliks varsel.
  //
  // Derfor henter toasten UDEN `aktiv`. Den er den eneste af de tre der skal.
  const hentNu = useCallback(() => {
    if (!apiBaseUrl) return
    const version = ++requestVersion.current
    hentNotifikationer({ apiBaseUrl, authToken })
      .then((f) => {
        if (!alive.current || version !== requestVersion.current) return
        const aabne = f.poster.filter((p) => !p.foraeldet)

        if (kendte.current === null) {
          // Foerste svar: baseline. Ingen toasts — ellers ville et opstart
          // med mange aabne poster dumpe dem alle i hovedet paa brugeren.
          kendte.current = new Set(aabne.map(toastNoegle))
          return
        }

        const nye = aabne.filter((p) => !kendte.current!.has(toastNoegle(p)))
        if (!nye.length) return
        nye.forEach((p) => kendte.current!.add(toastNoegle(p)))

        // Lyden foelger den FOERSTE nye post — en lyd pr. post ville blive
        // en lydsalve naar flere lander i samme hentning.
        const foerste = nye[0]
        if (foerste) spilToastKlang(toastTone(foerste))

        setKoe((k) => {
          const nyeIds = new Set(nye.filter((p) => p.slags === 'release').map((p) => p.id))
          const udenGammelReleasefase = k.filter((t) => t.kind !== 'notif' || !nyeIds.has(t.post.id))
          return [...udenGammelReleasefase, ...nye.map((p) => ({
            kind: 'notif' as const, nogle: toastNoegle(p), post: p,
          }))].slice(-MAKS_KOE)
        })
      })
      .catch(() => { /* pollet/WS daekker; en fejlet hentning maa ikke stoeje */ })
  }, [apiBaseUrl, authToken])

  /** Agent-approvals — den anden kilde (14/10-2026).
   *
   *  Der findes INTET WS-signal for dem: `notifikation.ny` udsendes naar en
   *  notifikations-raekke foedes, og en agent-approval foeder ingen. Polling er
   *  derfor den eneste vej hertil — og den faar sin EGEN ro-noegle. Delte den
   *  noegle med klokken/feedet, kunne deres poll svare «nej» for toasten og
   *  sluge posten; praecis den fejl blev maalt 8/10-2026.
   */
  const hentKontraktNu = useCallback(() => {
    if (!apiBaseUrl) return
    const version = ++kontraktVersion.current
    getKontraktFeed({ apiBaseUrl, authToken })
      .then((f) => {
        if (!alive.current || version !== kontraktVersion.current) return
        // Udvalget bor i API-laget, ikke her (14/10-2026): kortet over
        // composeren spoerger praecis det samme — hvilke godkendelser venter —
        // og svarede foer ad sin egen vej. Nu er der ét sted at rette, og
        // fladerne kan ikke laengere VÆLGE forskelligt, kun VISE forskelligt.
        const ventende = ventendeGodkendelser(f.cards)

        if (kendteAgent.current === null) {
          kendteAgent.current = new Set(ventende.map((k) => k.approval!.approval_id))
          return
        }

        const nye = ventende.filter((k) => !kendteAgent.current!.has(k.approval!.approval_id))
        if (!nye.length) return
        nye.forEach((k) => kendteAgent.current!.add(k.approval!.approval_id))
        spilToastKlang('neutral')
        setKoe((k) => [...k, ...nye.map((c) => ({ kind: 'agent' as const, nogle: c.approval!.approval_id, card: c }))].slice(-MAKS_KOE))
      })
      .catch(() => { /* pollet daekker; en fejlet hentning maa ikke stoeje */ })
  }, [apiBaseUrl, authToken])

  // Pollet — det er SIKKERHEDSNETTET.
  //
  // ── RO-LOFTET BLEV FJERNET HER (maalt 2/11-2026) ──────────────────────
  // Her stod `if (maaPolle('notifikationer', 8000)) hentNu()`. Det SAA
  // rigtigt ud — kommentaren ovenfor advarer endda om praecis denne fejl —
  // men intervallet kaldte den gatede vej alligevel, og derfor var advarslen
  // virkningsloes.
  //
  // Maalt i en koerende browser: `Klokke.tsx:68` spoerger `maaPolle(
  // 'notifikationer', 8000)` og poller selv hvert 8000 ms. To komponenter,
  // SAMME noegle, SAMME vindue. Klokken naar foerst naesten hver gang, toasten
  // faar «nej», og posten bliver aldrig en toast. Resultatet var at forslag
  // (og alle andre nye poster) laa i feedet med `kan_afgoere: True` og aldrig
  // dukkede op i fladen — praecis den tavshed hele dagen handlede om.
  //
  // Ro-loftet har stadig en opgave: det skal holde PresenceHost og andre
  // baggrunds-kilder i skak. Men TOASTEN er ikke en baggrundskilde — den ER
  // varselet. En post der aldrig bliver vist fordi en anden komponent lige
  // spurgte, er ikke «ro», det er et tabt varsel.
  //
  // Derfor: pollingen gaar nu direkte til `hentNu`/`hentKontraktNu`. Begge
  // har deres egen versions-taeller, saa overlappende kald annullerer
  // hinanden i stedet for at give dobbelte toasts.
  const hent = useCallback(() => {
    hentNu()
    hentKontraktNu()
  }, [hentNu, hentKontraktNu])

  useEffect(() => {
    alive.current = true
    const versions = requestVersion
    hent()
    const id = window.setInterval(hent, 8000)
    return () => { alive.current = false; versions.current++; window.clearInterval(id) }
  }, [hent])

  // Live-vejen — samme bus og samme filter som Klokke. Pollingen er
  // sikkerhedsnettet; DETTE er grunden til at en ny post dukker op med det
  // samme i stedet for op til otte sekunder senere.
  useEffect(() => {
    if (!apiBaseUrl) return
    let ws: WebSocket | null = null
    try {
      ws = openEventSocket({ apiBaseUrl, authToken })
      ws.onmessage = (e) => {
        try {
          const kind = String(JSON.parse(String(e.data))?.kind || '')
          if (kind.startsWith('notifikation.')) hentNu()
        } catch { /* ikke-JSON paa bussen er ikke vores */ }
      }
      ws.onerror = () => { /* pollet daekker */ }
    } catch { /* pollet daekker */ }
    return () => { try { ws?.close() } catch { /* noop */ } }
  }, [apiBaseUrl, authToken, hentNu])

  useEffect(() => {
    const opdaterSynlighed = () => {
      const erSynlig = document.visibilityState !== 'hidden'
      setSynlig(erSynlig)
      // Begge kilder, og UDEN om ro-loftet — samme regel som WS-lytteren.
      // Kommer man tilbage til vinduet, skal man se hvad der venter nu, ikke
      // hvad der ventede for otte sekunder siden.
      if (erSynlig) { hentNu(); hentKontraktNu() }
    }
    document.addEventListener('visibilitychange', opdaterSynlighed)
    return () => document.removeEventListener('visibilitychange', opdaterSynlighed)
  }, [hentNu, hentKontraktNu])

  useEffect(() => {
    // Ankeret maales fra skrivefladen (28/10-2026). `.composer-area` er den
    // faktiske beholder — ChatView.tsx:1121 og CodeView.tsx:1342.
    //
    // `.composer-wrap` blev brugt foerst og var FORKERT: den klasse findes kun
    // i app.css:992, og ingen komponent renderer den. Maalt 28/10 i en
    // koerende browser: `document.querySelector('.composer-wrap')` svarede
    // null, saa ankeret faldt altid tilbage til CSS'ens 14px, og maale-koden
    // var doed kode der saa rigtig ud i en diff. Praecis den fejlklasse
    // tokens.test.ts:575 advarer om («.composer-wrap — begge views bruger
    // .composer-area»). Findes den ikke (fx PWA uden composer), falder vi
    // tilbage til CSS'ens 14px i stedet for at gaette et tal.
    // ── TO FEJL I DET FOERSTE ANKER (maalt og rettet 28/10-2026) ──────────
    //
    // 1. `querySelector('.composer-area')` tager den FOERSTE i DOM'en. Der
    //    findes TO i koden — ChatView.tsx:1121 og CodeView.tsx:1342 — og den
    //    forkerte kan vaere skjult eller ligge i en anden view. Ligger den
    //    hoejere oppe end den man faktisk staar paa, bliver
    //    `window.innerHeight - rect.top` STOR, og hele stakken hanger hoejt
    //    paa skaermen. Det er praecis Bjoerns klage: «nogen toasts vises
    //    hoejere op» — de ramte den forkerte skriveflade.
    //    Vi vaelger nu den SYNLIGE og NEDERSTE.
    //
    // 2. Ankeret blev maalt ÉN gang ved mount plus ved `resize`. Skrivefladen
    //    skifter hoejde af sig selv — flere linjer tekst, en vedhaengning, en
    //    notice — og saa pegede ankeret paa en position der ikke findes
    //    laengere. En `ResizeObserver` paa det valgte element holder det
    //    maalt, uanset hvad der skubber til det.
    let observeret: HTMLElement | null = null
    let ro: ResizeObserver | null = null

    const vaelg = (): HTMLElement | null => {
      const alle = Array.from(document.querySelectorAll('.composer-area')) as HTMLElement[]
      const synlige = alle.filter((el) => {
        const r = el.getBoundingClientRect()
        return r.width > 0 && r.height > 0 && el.offsetParent !== null
      })
      if (!synlige.length) return null
      // Den NEDERSTE vinder: det er den skriveflade brugeren ser.
      return synlige.reduce((a, b) =>
        (b.getBoundingClientRect().top > a.getBoundingClientRect().top ? b : a))
    }

    const maal = () => {
      const wrap = vaelg()
      if (wrap !== observeret) {
        ro?.disconnect()
        observeret = wrap
        if (wrap) {
          ro = new ResizeObserver(() => maal())
          ro.observe(wrap)
        }
      }

      // ── BUNDEN FOERST (Bjoern 1/11-2026) ──────────────────────────────
      // Her stod ubetinget `innerHeight - rect.top + 10`. Det loftede toasten
      // til skrivefeltets overkant OGSAA naar den laa ved siden af feltet, og
      // resultatet var et felt der svaevede i tomt rum ~50px over composeren.
      // Bjoerns ord: «de toast beskeder burde komme i bunden af appen i
      // hjoernet, men traekkes op over composer-hoejden».
      //
      // Selve reglen bor i `notifAnker.ts` som en REN funktion, saa den kan
      // testes uden layout-motor — jsdom svarer nuller paa alt geometrisk, og
      // en DOM-test ville derfor bestaa af den forkerte grund.
      const opm = document.querySelector('.opm-vaert') as HTMLElement | null
      const opmR = opm && opm.offsetParent !== null ? opm.getBoundingClientRect() : null
      const r = wrap ? wrap.getBoundingClientRect() : null

      setNotifBund(beregnNotifBund({
        innerHeight: window.innerHeight,
        innerWidth: window.innerWidth,
        composer: r ? { left: r.left, right: r.right, top: r.top } : null,
        // CSS: `.notif-toast { width: 268px; max-width: calc(100vw - 44px) }`.
        // Den faktiske bredde er derfor den mindste af de to — ellers regner
        // vi overlap forkert paa en smal skaerm.
        toastBredde: Math.min(TOAST_BREDDE, window.innerWidth - 44),
        hoejreMargin: TOAST_HOEJRE_MARGIN,
        bundGulv: TOAST_BUND_GULV,
        opmHoejde: opmR ? opmR.height : 0,
      }))
    }
    maal()
    window.addEventListener('resize', maal)
    return () => {
      window.removeEventListener('resize', maal)
      ro?.disconnect()
    }
  }, [])

  const luk = useCallback((nogle: string) => {
    setKoe((k) => k.filter((t) => t.nogle !== nogle))
  }, [])

  const aabn = useCallback((p: Notifikation, nogle: string) => {
    markNotificationsRead([p.id])
    onAabenSession?.(p.session_id)
    luk(nogle)
  }, [luk, onAabenSession])

  const afvis = useCallback((p: Notifikation, nogle: string) => {
    if (!config) return
    // To slags poster, to veje — og forskellen er `kan_afgoere`:
    //   en post der KRAEVER et svar afgoeres (approved=false = afvist),
    //   en ren orientering lukkes.
    const kald = p.kan_afgoere
      ? afgoerNotifikation(config, p.id, false)
      : setNotifikation(config, p.id)
    // Optimistisk: feltet forsvinder straks. Fejler kaldet, kommer posten
    // tilbage ved naeste hentning — den forsvinder ikke af sig selv af den
    // grund, og serveren er stadig kilden.
    luk(nogle)
    void kald.catch(() => { /* naeste hentning genopretter sandheden */ })
  }, [config, luk])
  // KØEN ER IKKE EN VISNING (28/10-2026). Her stod `koe.map` over ALLE poster,
  // mens `slice(-3)` ved indsættelse havde kastet alt over tre væk. To fejl i
  // samme mekanisme: post 4-6 blev smidt ud (brugeren fik aldrig sit varsel),
  // og havde de ligget i køen, var de blevet vist SAMTIDIG i stedet for
  // efter hinanden.
  //
  // Nu bærer køen ALT, og kun de første MAKS_SYNLIGE monteres. En post der
  // venter er ikke monteret, saa dens nedtaelling — en CSS-animation der
  // starter ved mount — loeber ikke. Den begynder foerst naar feltet rykker
  // ind. Det er praecis den adfaerd man vil have: tiden maales fra man kan SE
  // posten, ikke fra den ankom.
  //
  // Naar et felt udloeber eller afvises, fjernes det fra køen (`luk`), og den
  // næste glider ind af sig selv — der er ingen JS-timer der skal rykke den.
  const synlige = koe.slice(0, MAKS_SYNLIGE)
  if (!synlige.length) return null

  return (
    <div className="notif-toast-lag" role="status" aria-live="polite"
         style={notifBund === null ? undefined : { ['--notif-bund' as string]: `${notifBund}px` }}>
      {synlige.map((t) => t.kind === 'notif' ? (
        <ToastKort key={t.nogle} post={t.post}
                   synlig={synlig}
                   onAabn={() => aabn(t.post, t.nogle)}
                   onAfvis={() => afvis(t.post, t.nogle)}
                   onLuk={() => luk(t.nogle)} />
      ) : (
        <AgentToastKort key={t.nogle} card={t.card} config={config}
                        onLuk={() => luk(t.nogle)} />
      ))}
    </div>
  )
}

function ToastKort({ post, synlig, onAabn, onAfvis, onLuk }: {
  post: Notifikation
  synlig: boolean
  onAabn: () => void
  onAfvis: () => void
  /** Fjern feltet UDEN at afvise posten — den bliver saa liggende i feedet. */
  onLuk: () => void
}) {
  const [ude, setUde] = useState(false)
  const [ind, setInd] = useState(false)

  // Glider ind i naeste frame — uden det springer overgangen over, fordi
  // elementet ikke har haft en «foer»-tilstand at animere fra.
  useEffect(() => {
    const id = requestAnimationFrame(() => setInd(true))
    return () => cancelAnimationFrame(id)
  }, [])

  // Nedtaellingen er en CSS-animation, ikke en JS-taeler. Det er ikke en
  // smagssag: hover-pause bliver da én regel (`animation-play-state`) i
  // stedet for bogfoering af forloeben tid, og `animationend` er det praecise
  // signal om at tiden er loebet — en ramme-taeler kunne drive fra den linje
  // brugeren faktisk ser.
  //
  // Naar den loeber ud, forsvinder FELTET — posten afvises IKKE. Det er hele
  // forskellen: at lade et felt ligge i syv sekunder er ikke det samme som at
  // sige nej til en godkendelse. Ref, ikke afhaengighed — en ny `onLuk`-
  // reference maa ikke nulstille den igangvaerende fade.
  const lukRef = useRef(onLuk)
  lukRef.current = onLuk
  useEffect(() => {
    if (!ude) return
    const id = window.setTimeout(() => lukRef.current(), 520)
    return () => window.clearTimeout(id)
  }, [ude])

  const Ikon = IKON[post.slags] ?? Bell
  const tone = toastTone(post)
  const releasePhase = post.slags === 'release' ? post.data?.phase : undefined
  const [installerer, setInstallerer] = useState(false)
  const klasse = [
    'notif-toast',
    ind ? 'er-ind' : '',
    ude ? 'er-ude' : '',
    tone === 'fejl' ? 'er-fejl' : tone === 'ok' ? 'er-ok' : '',
  ].filter(Boolean).join(' ')

  return (
    <div className={klasse}
         onClick={onAabn}
         role="button" tabIndex={0}
         onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onAabn() } }}>
      <span className="notif-toast-ikon" aria-hidden="true"><Ikon size={13} /></span>
      <div className="notif-toast-indhold">
        <div className="notif-toast-slags">{post.slags.replace(/_/g, ' ')}</div>
        <div className="notif-toast-titel">{post.titel}</div>
        {post.tekst && <p className="notif-toast-tekst">{post.tekst}</p>}
        {post.slags === 'release' && post.data && <div className="notif-release-status">
          <div className="notif-release-progress" role="progressbar"
               aria-label="Build-fremdrift" aria-valuemin={0} aria-valuemax={100}
               aria-valuenow={Math.max(0, Math.min(100, post.data.progress ?? 0))}>
            <span style={{ width: `${Math.max(0, Math.min(100, post.data.progress ?? 0))}%` }} />
          </div>
          <span>{post.data.label}</span>
        </div>}
        <div className="notif-toast-knapper">
          {releasePhase === 'ready' && updatesBridge()?.installNow ? <button type="button" className="primaer"
                  disabled={installerer}
                  onClick={(e) => {
                    e.stopPropagation(); setInstallerer(true)
                    void updatesBridge()!.installNow!().finally(() => setInstallerer(false))
                  }}>{installerer ? 'Henter…' : 'Installér nu'}</button> : <button type="button" className="primaer"
                  onClick={(e) => { e.stopPropagation(); onAabn() }}>Åbn</button>
          }
          <button type="button"
                  onClick={(e) => { e.stopPropagation(); onAfvis() }}>
            {post.kan_afgoere ? 'Afvis' : 'Luk'}
          </button>
        </div>
      </div>
      <button type="button" className="notif-toast-luk" aria-label="Luk feltet"
              onClick={(e) => { e.stopPropagation(); onLuk() }}>
        <X size={12} />
      </button>
      <span className="notif-toast-nedtaelling" aria-hidden="true"
            style={{ animationDuration: `${LEVETID_MS}ms`, animationPlayState: synlig ? undefined : 'paused' }}
            onAnimationEnd={() => { if (synlig) setUde(true) }} />
    </div>
  )
}

/** Et agent-kort i toasten: en godkendelse der VENTER paa et svar.
 *
 *  Forskellen fra `ToastKort` er ikke kun kilden — det er at denne IKKE
 *  forsvinder af sig selv. En notifikation er et engangs-varsel; en
 *  godkendelse er en opgave der staar aaben indtil nogen svarer. Lod man den
 *  falde efter syv sekunder, ville man have genskabt praecis det problem
 *  knapperne skal loese: at man ikke kan naa at svare.
 *
 *  Derfor ingen `notif-toast-nedtaelling` her — og derfor er der heller ingen
 *  `onAnimationEnd` der fjerner feltet. Den bliver staaende til Godkend, Afvis
 *  eller X.
 *
 *  Knapperne er `AgentFeedCardBody`s egne — samme vej som feedet og kortet over
 *  composeren bruger (`afgoerAgentApproval` med digest OG origin_session_id).
 *  Ingen ny afgoerelses-rute, ingen ny server-kode.
 */
function AgentToastKort({ card, config, onLuk }: {
  card: FeedCard
  config: ApiConfig | null
  onLuk: () => void
}) {
  const [ind, setInd] = useState(false)
  const [fejl, setFejl] = useState('')
  const sessionCtx = useContext(SessionContext)

  // Glider ind i naeste frame — samme grund som ToastKort: uden en
  // «foer»-tilstand at animere fra springer overgangen over.
  useEffect(() => {
    const id = requestAnimationFrame(() => setInd(true))
    return () => cancelAnimationFrame(id)
  }, [])

  const Ikon = agentKortIkon(card)
  // 22/12-2026: Toasten bor i det globale lag og vises uanset hvilken samtale
  // der er aaben. Uden kilde-markering ligner en agent-godkendelse fra en
  // anden samtale noget der hoerer til den aabne samtale — samme fejl som
  // GodkendelsesKort.tsx lukkede med `originLabel`. Vis derfor oprindelsen,
  // naar `origin_session_id` er en ANDEN samtale end den aabne (eller der ikke
  // er nogen aaben samtale).
  const activeSessionId = sessionCtx?.activeId ?? null
  const fraAndenSamtale = !!card.origin_session_id && card.origin_session_id !== activeSessionId
  const oprindelsesTitel = fraAndenSamtale
    ? sessionCtx?.sessions.find((s) => s.id === card.origin_session_id)?.title
    : undefined
  const originLabel = fraAndenSamtale
    ? (oprindelsesTitel ? `fra «${oprindelsesTitel}»` : 'fra en anden samtale')
    : undefined

  return (
    <div className={`notif-toast notif-toast-agent${ind ? ' er-ind' : ''}`}
         role="status">
      <span className="notif-toast-ikon" aria-hidden="true"><Ikon size={13} /></span>
      <div className="notif-toast-indhold">
        <div className="notif-toast-slags">godkendelse</div>
        <div className="notif-toast-titel">{card.title}</div>
        {originLabel && <div className="notif-toast-oprindelse">{originLabel}</div>}
        {/* `onChanged` lukker feltet: er posten afgjort, venter den ikke
            laengere. `onError` VISER fejlen frem for at sluge den — en
            afgoerelse der ikke gik igennem maa ikke se ud som om den gjorde. */}
        {config && (
          <AgentFeedCardBody config={config} card={card}
                             onChanged={onLuk} onError={setFejl} />
        )}
        {fejl && <p className="notif-toast-fejl">{fejl}</p>}
      </div>
      <button type="button" className="notif-toast-luk" aria-label="Luk feltet"
              onClick={(e) => { e.stopPropagation(); onLuk() }}>
        <X size={12} />
      </button>
    </div>
  )
}
