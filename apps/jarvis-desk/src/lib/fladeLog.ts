/**
 * Klientlog ved renderbeslutningen — fire målepunkter, ingen guard.
 *
 * ## Hvorfor den findes (25/10-2026)
 *
 * `MarkdownRenderer` falder lydløst tilbage til `ChatCodeBlock` når en
 * `jarvis-ui`-blok ikke kan blive en flade. Intet blev logget. Fire diagnoser
 * i træk pegede derfor forkert: fejlen var usynlig præcis dér hvor
 * beslutningen blev truffet.
 *
 * Dette er en MÅLING, ikke et fix. Den retter intet, blokerer intet og
 * afviser intet — den fortæller hvad browseren faktisk så.
 *
 * ## Hvorfor en sender og ikke `apiFetch` direkte
 *
 * `MarkdownRenderer` ligger dybt i træet og kender hverken API-base eller
 * token. At trække `config` hele vejen ned ville røre hver komponent mellem
 * `ChatView` og rendereren for at løse et observabilitets-behov. Senderen
 * sættes ét sted hvor `config` findes (`ChatView`), og rendereren kalder en
 * funktion der ikke kender transporten.
 *
 * ## Rate-limiter
 *
 * Streaming kalder rendereren mange gange i sekundet. Nøglen er
 * `udfald + lang + blokkens første 40 tegn` (aldrig længden — den vokser), så den SAMME fejl
 * kun rapporteres én gang — også når blokken re-rendres. Derudover et loft pr.
 * session, så en ukendt fejlform ikke kan oversvømme serveren.
 */

export type FladeUdfald = 'native' | 'native-delvis' | 'settle-afvigelse' | 'parse-null' | 'wrong-lang' | 'no-pre-node'

export interface FladeSnapshot {
  /** Visible-run-id'et ved renderbeslutningen. */
  run_id: string
  /** Besked-id findes først efter renderbeslutningen og er derfor tomt endnu. */
  besked_id: string
  udfald: FladeUdfald
  /** Teksten FØR `stabilizeStreamingMarkdown`. */
  foer: string
  /** Teksten EFTER `stabilizeStreamingMarkdown`. */
  efter: string
  /** Den konkrete markdown-blok ReactMarkdown modtog. */
  blok: string
  /** `className` i `pre`-grenen. */
  className: string
  /** Udledt sprog fra `className`. */
  lang: string
  /** Kodeindholdet i `pre`-grenen. */
  kode: string
}

export type FladeObservation = Omit<FladeSnapshot, 'run_id' | 'besked_id'>

type Sender = (snapshot: FladeObservation) => void

/** Berig en renderobservation ved sendetid, så en langlivet sender ikke får et stale run-id. */
export function opretFladeLogSender(
  hentRunId: () => string | null,
  send: (snapshot: FladeSnapshot) => void,
): Sender {
  return (snapshot) => send({
    udfald: snapshot.udfald,
    foer: '', efter: '', blok: '', className: '', lang: '', kode: '',
    run_id: hentRunId() ?? '',
    besked_id: '',
  })
}

/** Sættes af `ChatView`, hvor API-base og token er kendt. */
let sender: Sender | null = null

const sendt = new Set<string>()

/** Et loft pr. sidevisning. En ukendt fejlform må ikke kunne oversvømme. */
export const MAKS_PR_SESSION = 50

export function saetFladeLogSender(fn: Sender | null): void {
  sender = fn
}

/** Én nøgle pr. unik fejlform — ikke pr. render. */
export function fladeLogNoegle(s: FladeObservation): string {
  // Ikke blok-længden: den vokser ~6 tegn pr. streaming-tick (målt 5/11-2026:
  // 39 ticks = 39 nøgler). Kun et stabilt, kort præfiks.
  return `${s.udfald}|${s.lang}|${s.blok.slice(0, NOEGLE_PRAEFIKS)}`
}

const NOEGLE_PRAEFIKS = 40

export function logFlade(s: FladeObservation): void {
  if (!sender) return
  if (sendt.size >= MAKS_PR_SESSION) return
  const noegle = fladeLogNoegle(s)
  if (sendt.has(noegle)) return
  sendt.add(noegle)
  try {
    sender(s)
  } catch {
    // fail-open: en log der kaster må aldrig koste en rendering
  }
}

/** Kun til test: glem hvad der er sendt, så en test kan køre fra nul. */
export function nulstilFladeLog(): void {
  sendt.clear()
  sender = null
}
