import { createContext, useContext, useMemo, useRef, useState, type ReactNode } from 'react'
import { createSession, getRoutineUpdates, getSession, listSessions } from '../lib/apiClient'
import { parseBlocks } from '../lib/persistedBlocks'
import type { ApiConfig, ChatMessage, ChatSession } from '../lib/types'
import { mergeRoutineMessages } from '../lib/routineMessageMerge'
import { markRoutineCapability, routineCapabilityObserved } from '../lib/routineCapability'

// G1 (spec §10) — porteret fra desk's bevist-virkende mergeServer-bro
// (apps/jarvis-desk/src/contexts/SessionContext.tsx:158). Mobilen wholesale-
// replacede før beskeder uden merge (`setMessages(result.messages)`), så HVER
// foreground-resync / busy→idle-poll / notif-tap der kaldte select() midt i
// svar-halen kunne wipe det netop-streamede local-assistant-snapshot →
// "svaret forsvinder ved reload". De nye retry-events (§4.1) udløser racen
// OFTERE (flere refresh-triggers). Broen bevarer det lokale snapshot indtil
// serverens transcript har INDHENTET (sidste server-besked = assistant).

type ClientStatus =
  | 'optimistic_user'
  | 'streaming_assistant'
  | 'server_confirmed'
  | 'server_missing_keep_stream'

export interface LocalMessage extends ChatMessage {
  clientStatus?: ClientStatus
}

interface SessionContextValue {
  sessions: ChatSession[]
  activeId: string | null
  activeSession: ChatSession | null
  messages: LocalMessage[]
  loading: boolean
  sessionLoadError: string
  /**
   * Hent listen for én flade og RETURNÉR den.
   *
   * Returværdien er ikke kosmetik: `setSessions` er asynkront, så en kalder der
   * skal bruge listen lige efter (fladeskiftet, der skal afgøre om den huskede
   * samtale hører til DENNE flade) læste ellers den forrige flades liste fra
   * sin closure og fandt aldrig noget. Målt 18/10-2026: skiftet landede derfor
   * altid på en ny chat i stedet for den huskede samtale.
   */
  refresh: (config: ApiConfig, art?: 'chat' | 'code', background?: boolean) => Promise<ChatSession[]>
  select: (config: ApiConfig, sessionId: string, background?: boolean, expectedKind?: 'chat' | 'code', fullHistory?: boolean) => Promise<ChatSession>
  create: (config: ApiConfig, titel?: string, art?: 'chat' | 'code', beforeActivate?: (id: string) => void) => Promise<ChatSession>
  appendLocalMessage: (message: ChatMessage) => void
  mergeRoutineUpdates: (sessionId: string, messages: ChatMessage[]) => void
  replaceMessages: (messages: ChatMessage[]) => void
  /** Ryd aktiv samtale → tom chat-skærm (session oprettes først ved første send). */
  newChat: (switching?: boolean) => void
}

const SessionContext = createContext<SessionContextValue | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [sessions, setSessions] = useState<ChatSession[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [activeSession, setActiveSession] = useState<ChatSession | null>(null)
  const [messages, setMessages] = useState<LocalMessage[]>([])
  const [loading, setLoading] = useState(false)
  const [sessionLoadError, setSessionLoadError] = useState('')
  // Den server-liste der sidst blev flettet ind — se select().
  const sidstFlettet = useRef<ChatMessage[] | null>(null)
  const activeIdRef = useRef(activeId)
  activeIdRef.current = activeId
  const listGeneration = useRef(0)
  const selectionGeneration = useRef(0)
  const opening = useRef(false)
  const expanded = useRef<string | null>(null)
  const expanding = useRef<number | null>(null)
  const routineIds = useRef<{ sessionId: string; ids: Set<string> }>({ sessionId: '', ids: new Set() })

  const value = useMemo<SessionContextValue>(
    () => ({
      sessions,
      activeId,
      activeSession,
      messages,
      loading,
      sessionLoadError,
      refresh: async (config, art, background = false) => {
        const ticket = ++listGeneration.current
        if (!background) setLoading(true)

        try {
          const liste = await listSessions(config, art)
          if (ticket === listGeneration.current) setSessions(liste)
          return liste
        } finally {
          if (!background && ticket === listGeneration.current && !opening.current) setLoading(false)
        }
      },
      select: async (config, sessionId, background = false, expectedKind, fullHistory = false) => {
        // A delayed Desk refresh must never supersede a tap or mode change.
        if (background && (opening.current || activeIdRef.current !== sessionId ||
            (!fullHistory && expanding.current === selectionGeneration.current))) {
          throw new Error('Session selection superseded')
        }
        const generation = ++selectionGeneration.current
        if (fullHistory) expanding.current = generation
        if (!background) {
          opening.current = true
          setSessionLoadError('')
          setLoading(true)
        }

        try {
          if (sessionId.startsWith('routine-')) {
            try {
              const result = await getRoutineUpdates(config, sessionId)
              if (generation !== selectionGeneration.current) throw new Error('Session selection superseded')
              if (result.mode === 'legacy') {
                if (await routineCapabilityObserved(config.apiBaseUrl)) throw new Error('Rutinesikkerhed er ændret')
                if (generation !== selectionGeneration.current) throw new Error('Session selection superseded')
              } else if (result.mode === 'scoped') {
                await markRoutineCapability(config.apiBaseUrl)
                if (generation !== selectionGeneration.current) throw new Error('Session selection superseded')
              } else throw new Error('Ugyldigt rutinesvar')
              if (!Array.isArray(result.messages)) throw new Error('Ugyldigt rutinesvar')
              const session = sessions.find((item) => item.id === sessionId)
                ?? { id: sessionId, title: 'Rutine', updated_at: '' }
              const sameSession = activeIdRef.current === sessionId
              const previous = routineIds.current.sessionId === sessionId ? routineIds.current.ids : new Set<string>()
              activeIdRef.current = sessionId
              setActiveId(sessionId)
              setActiveSession(session)
              sidstFlettet.current = null
              routineIds.current = { sessionId, ids: new Set(result.messages.map((item) => item.id)) }
              setMessages((local) => sameSession ? mergeRoutineMessages(local, result.messages, previous) : result.messages)
              return session
            } catch (error) {
              if (generation === selectionGeneration.current) {
                setSessionLoadError('Rutinesamtalen kan ikke indlæses sikkert. Opdater serveren, eller prøv igen senere.')
              }
              if (generation === selectionGeneration.current && activeIdRef.current === sessionId) {
                activeIdRef.current = null
                sidstFlettet.current = null
                routineIds.current = { sessionId: '', ids: new Set() }
                setActiveId(null)
                setActiveSession(null)
                setMessages([])
              }
              throw error
            }
          }
          // The server applies the window only to Code. A selected older
          // message must stay visible after a Desk poll or resume.
          const recent = !fullHistory && !(activeIdRef.current === sessionId && expanded.current === sessionId)
          const result = await getSession(config, sessionId, recent)
          if (generation !== selectionGeneration.current) throw new Error('Session selection superseded')
          if (expectedKind && (result.session.kind !== expectedKind || result.session.archived)) {
            throw new Error('Samtalen hører ikke til her')
          }
          if (fullHistory && result.session.history_truncated) throw new Error('Historikken er ufuldstændig')
          expanded.current = recent ? null : sessionId
          const sameSession = activeIdRef.current === null || activeIdRef.current === result.session.id
          activeIdRef.current = result.session.id
          setActiveId(result.session.id)
          setActiveSession(result.session)
          if (expectedKind) setSessions(rows => rows.some(r => r.id === sessionId) ? rows : [result.session, ...rows])
          // 304: intet nyt fra serveren — lad listen være, så 2.672 beskeder
          // ikke flettes og tegnes forfra ved hver poll. KUN hvis det netop er
          // DEN liste vi sidst flettede ind; er listen skiftet siden (ny
          // samtale, replaceMessages), skal den bygges igen.
          if (sameSession && result.uaendret && sidstFlettet.current === result.messages) return result.session
          sidstFlettet.current = result.messages
          // G1: flet i stedet for at wholesale-replace, så et endnu-ikke-
          // persisteret local-assistant-snapshot ikke blank-forsvinder når en
          // resync/poll-select rammer midt i svar-halen.
          setMessages((local) => mergeServer(sameSession ? local : [], result.messages))
          // Returnér sessionen: kalderen skal kunne se dens ART og rette
          // fladen efter den. To kilder der kan blive uenige er ikke to
          // kilder — det er én der lyver halvdelen af tiden.
          return result.session
        } catch (error) {
          const status = (error as { statusCode?: number } | null)?.statusCode
          if (!sessionId.startsWith('routine-') && generation === selectionGeneration.current && (status === 403 || status === 404)) {
            setSessions((rows) => rows.filter((s) => s.id !== sessionId))
            if (!activeIdRef.current || activeIdRef.current === sessionId) {
              activeIdRef.current = null
              sidstFlettet.current = null
              setActiveId(null)
              setActiveSession(null)
              setMessages([])
              setSessionLoadError('Samtalen er ikke længere tilgængelig.')
            }
          }
          throw error
        } finally {
          if (expanding.current === generation) expanding.current = null
          if (!background && generation === selectionGeneration.current) {
            opening.current = false
            setLoading(false)
          }
        }
      },
      create: async (config, titel, art, beforeActivate) => {
        const generation = ++selectionGeneration.current
        opening.current = true
        setLoading(true)
        let session: ChatSession
        try {
          session = await createSession(config, titel ?? 'Ny samtale', art ?? 'chat')
          if (generation !== selectionGeneration.current) throw new Error('Session selection superseded')
        } finally {
          if (generation === selectionGeneration.current) {
            opening.current = false
            setLoading(false)
          }
        }
        beforeActivate?.(session.id)
        activeIdRef.current = session.id
        setActiveSession(session)
        setSessionLoadError('')
        setSessions((current) => [session, ...current.filter((item) => item.id !== session.id)])
        setActiveId(session.id)
        sidstFlettet.current = null
        setMessages([])
        return session
      },
      appendLocalMessage: (message) => {
        // Markér klient-status efter rolle (mirror af desk's appendOptimistic/
        // reconcile-split): bruger-beskeder er optimistiske; lokalt-streamede
        // assistant-snapshots er "server_missing_keep_stream" — broen der holdes
        // i live indtil serveren har persisteret svaret.
        const clientStatus: ClientStatus =
          message.role === 'assistant' ? 'server_missing_keep_stream' : 'optimistic_user'
        setMessages((current) => {
          if (message.role === 'assistant') {
            const final = assistantFinalText(message)
            // Efter en baggrunds-genforbindelse kan et afsluttet run afspilles
            // igen fra relay-bufferen. Serverens svar kan allerede staa her,
            // men have en anden samling mellemtekster end live-snapshottet.
            // Det sidste tekststykke er det samme endelige svar i begge.
            for (let i = current.length - 1; i >= 0 && current[i]?.role !== 'user'; i--) {
              if (current[i]?.role === 'assistant' && final && assistantFinalText(current[i]!) === final) {
                return current
              }
            }
          }
          // Et 304 betyder kun at SERVEREN er uaendret. En ny lokal bro skal
          // stadig flettes ved naeste select(), ellers kan den blive staaende
          // ved siden af serverens kopi i det uendelige.
          sidstFlettet.current = null
          return [...current, { ...message, clientStatus }]
        })
      },
      replaceMessages: (nextMessages) => {
        sidstFlettet.current = null
        setMessages(nextMessages)
      },
      mergeRoutineUpdates: (sessionId, updates) => {
        if (activeIdRef.current !== sessionId) return
        const previous = routineIds.current.sessionId === sessionId ? routineIds.current.ids : new Set<string>()
        routineIds.current = { sessionId, ids: new Set(updates.map((item) => item.id)) }
        sidstFlettet.current = null
        setMessages((local) => mergeRoutineMessages(local, updates, previous))
      },
      /**
       * Ryd aktiv samtale → den tomme chat-skærm. Samtalen oprettes først ved
       * første send, så et fladeskift ikke efterlader en tom session i listen.
       *
       * Findes fordi fladeskiftet skal kunne lande på «ny chat» når fladen
       * ikke har en husket samtale (Bjørn 18/10-2026).
       */
      newChat: (switching = false) => {
        if (switching) {
          listGeneration.current++
          setSessions([])
        }
        selectionGeneration.current++
        expanded.current = null
        opening.current = false
        setActiveSession(null)
        setLoading(false)
        sidstFlettet.current = null
        activeIdRef.current = null
        routineIds.current = { sessionId: '', ids: new Set() }
        setActiveId(null)
        setMessages([])
        setSessionLoadError('')
      }
    }),
    [activeId, activeSession, loading, messages, sessions, sessionLoadError]
  )

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

/** Saml en bruger-beskeds tekst-indhold (til indholds-afdublering). Mobil-content
 *  er en streng, men vi tåler en blok-liste defensivt (parity med desk). */
function userText(message: ChatMessage): string {
  const content = message.content as unknown
  if (typeof content === 'string') return content.trim()
  if (Array.isArray(content)) {
    return content
      .filter((b): b is { type: string; text?: string } => !!b && typeof b === 'object')
      .filter((b) => b.type === 'text')
      .map((b) => b.text || '')
      .join('')
      .trim()
  }
  return ''
}

/** Normalisér en assistant-beskeds synlige tekst til run-afdublering (parity med
 *  desk's assistantNorm). Bro-kopien og serverens normaliserede kopi af SAMME
 *  svar genkendes som ÉT. Konservativ: kun ren tekst — afviger indholdet er det
 *  IKKE et match, og broen bevares. */
function assistantNorm(message: ChatMessage): string {
  const content = message.content as unknown
  let raw = ''
  if (typeof content === 'string') raw = content
  else if (Array.isArray(content)) {
    raw = content
      .filter((b): b is { type: string; text?: string } => !!b && typeof b === 'object')
      .filter((b) => b.type === 'text')
      .map((b) => b.text || '')
      .join('')
  }
  return raw.replace(/\s+/g, ' ').trim()
}

function assistantFinalText(message: ChatMessage): string {
  const blocks = parseBlocks(message)
  const last = blocks && [...blocks].reverse().find((block) => block.type === 'text' && block.text?.trim())
  return (last?.text ?? assistantNorm(message)).replace(/\s+/g, ' ').trim()
}

/**
 * Flet server-beskeder ind. Server-beskeder bliver 'server_confirmed'. Lokale
 * beskeder serveren endnu IKKE har (optimistic_user / server_missing_keep_stream)
 * BEVARES — så en endnu-ikke-persisteret besked aldrig blank-forsvinder.
 *
 * Porteret 1:1 fra desk (SessionContext.tsx:158). serverCaughtUp = sidste
 * server-besked er assistant: i et multi-runde tool-tur persisterer backend
 * mellem-rundes assistant-tekst FØR de efterfølgende tool-resultater, så
 * transcript'en kan stå [...user, assistant(mellem), tool, tool] mens det
 * ENDELIGE svar endnu ikke er gemt. Slutter den på en tool/non-assistant kører
 * en runde stadig → broen SKAL bevares. Afdublering på BÅDE id og bruger-tekst
 * (klient-id ≠ server-id for den persisterede kopi).
 */
// Only optimistic messages need text/ID reconciliation. Do not decode every
// assistant block in a long Desk session to compare it to an empty local list.
const confirmed = new WeakMap<ChatMessage[], LocalMessage[]>()
function mergeServer(local: LocalMessage[], server: ChatMessage[]): LocalMessage[] {
  if (!local.some(m => m.clientStatus === 'optimistic_user' || m.clientStatus === 'server_missing_keep_stream')) {
    const cached = confirmed.get(server)
    if (cached) return cached
    const rows = server.map(m => ({ ...m, clientStatus: 'server_confirmed' as const }))
    confirmed.set(server, rows)
    return rows
  }
  const serverIds = new Set(server.map((m) => m.id))
  const serverUserTexts = new Set(
    server.filter((m) => m.role === 'user').map(userText).filter(Boolean)
  )
  const result: LocalMessage[] = server.map((m) => ({
    ...m,
    clientStatus: 'server_confirmed' as ClientStatus
  }))
  const lastMsg = server.length > 0 ? server[server.length - 1] : undefined
  const serverCaughtUp = lastMsg?.role === 'assistant'
  // RUN-AFDUBLERING (Bjørn 2026-06-29, "3 svar lander samtidig"; porteret fra
  // desk): én bro-kopi og serverens persisterede kopi af SAMME run er ÉT svar.
  // I en multi-runde tool-tur står transcript'en transient [...assistant(svar),
  // tool, tool] (næste runde startede), så serverCaughtUp=false selvom svaret
  // ALLEREDE er persisteret → broen blev holdt ved siden af serverens kopi →
  // dublet. Nu: så snart serveren har en assistant hvis normaliserede tekst
  // matcher broens, er svaret persisteret → drop broen uanset tool-halen.
  // Konservativt: kræver tekst-match (intet match → distinkt svar → broen bevares).
  const serverAsstTexts = new Set(
    server.filter((m) => m.role === 'assistant').map(assistantNorm).filter(Boolean)
  )
  // DELVIS MATCH (målt 6/10-2026, Bjørn: «mobil klienten viser 2 beskeder i
  // chatview når du svarer»). Broen bærer HELE turen — `blocksToAssistantText`
  // joiner alle text-blokke fra den levende stream. Serveren persisterer derimod
  // alle text-blokke UNDTAGEN den første (målt: `content == join(blok 1..slut)`
  // på message-48f9616a og message-e46058df). Teksterne er derfor ALDRIG ens,
  // den eksakte match ovenfor fejler, og da transcriptet samtidig slutter på en
  // tool-række (81.750 tool-rækker i DB'en) er serverCaughtUp=false → broen blev
  // holdt VED SIDEN AF serverens kopi, og slutteksten stod to gange på skærmen.
  //
  // Reglen her: broens ENDELIGE svar (sidste text-blok) skal kunne findes inde i
  // serverens samlede assistant-tekst. Minimum-længden forhindrer at en kort,
  // generisk linje giver falsk match — og et endnu ikke persisteret svar bevares.
  const serverAsstTekst = [...serverAsstTexts].join(' \n ')
  // Præcis sluttekst-match: serverens SIDSTE text-blok mod broens. Det er den
  // rene sammenligning — «er det endelige svar persisteret?» — og den kræver
  // hverken længde-grænse eller delvis match. `assistantFinalText` falder
  // tilbage til hele content-strengen når en besked ikke har blokke.
  const serverAsstSlut = new Set(
    server.filter((m) => m.role === 'assistant').map(assistantFinalText).filter(Boolean)
  )
  const MIN_SLUTTEKST = 24
  // RUN-ID: DEN PRÆCISE NØGLE (6/10-2026). De tre tekst-regler ovenfor er
  // heuristikker på en prosa serveren selv omskriver — og hver ny false-positive
  // har krævet en ny regel (eksakt match → sluttekst → delvis match med
  // længde-grænse). Serveren sender nu `run_id` med på de beskeder den VED hvem
  // der skrev, og broens eget id er `a-<run_id>`. Den match kan ikke brækkes af
  // en omskrivning, og den er heller ikke følsom over for at serveren dropper
  // den første text-blok (se DELVIS MATCH ovenfor).
  //
  // Heuristikkerne BEVARES som fallback: kortet i `besked_run_kobling` er tomt
  // efter en server-genstart, og uden dem ville dubletten blive permanent i
  // netop det tilfælde.
  const serverAsstRuns = new Set(
    server.filter((m) => m.role === 'assistant')
      .map((m) => String(m.run_id ?? '')).filter(Boolean)
  )
  // MOBILENS EGET ID-FORMAT. Desk bygger `a-<run_id>`; mobilen bygger
  // `local-assistant-<run_id>-<timestamp>` (StreamContext). Første udgave her
  // var en kopi af desks `startsWith('a-')` — altså død kode på mobilen, og en
  // test der pinnede mit eget opdigtede format ville have bekræftet den.
  // Run-id'et kan selv indeholde bindestreger (`visible-bd1727a4…`), så halen
  // ankres på tidsstemplets cifre og `(.+)` får resten.
  const BRO_ID = /^local-assistant-(.+)-\d+$/
  const broRun = (m: LocalMessage): string => BRO_ID.exec(m.id)?.[1] ?? ''
  for (const lm of local) {
    if (serverIds.has(lm.id)) continue
    if (lm.clientStatus === 'optimistic_user') {
      if (serverCaughtUp) continue // svaret er persisteret → bruger-beskeden er det også
      if (serverUserTexts.has(userText(lm))) continue // serveren har allerede samme tekst
      result.push(lm) // bruger-besked serveren endnu ikke har → behold som bro
    } else if (lm.clientStatus === 'server_missing_keep_stream') {
      const sluttekst = assistantFinalText(lm)
      const broensRun = broRun(lm)
      const persisted = (!!broensRun && serverAsstRuns.has(broensRun))
        || serverCaughtUp
        || serverAsstTexts.has(assistantNorm(lm))
        || serverAsstSlut.has(sluttekst)
        || (sluttekst.length >= MIN_SLUTTEKST && serverAsstTekst.includes(sluttekst))
      if (!persisted) result.push(lm) // bro indtil serveren persisterer svaret
    }
    // persisteret → drop placeholder; serverens rensede besked vises i stedet
  }
  return result
}

export { mergeServer, userText }

export function useSessions(): SessionContextValue {
  const context = useContext(SessionContext)

  if (!context) {
    throw new Error('useSessions must be used within SessionProvider')
  }

  return context
}
