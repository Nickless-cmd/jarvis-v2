import { useEffect, useRef, type Dispatch, type MutableRefObject, type SetStateAction } from 'react'
import { AppState, type AppStateStatus } from 'react-native'
import notifee, { EventType } from '@notifee/react-native'
import { cancelRunById, denyTool, getActiveRunSnapshot, getModelOptions, whoami } from '../lib/apiClient'
import { loadLastSession, saveLastSession } from '../lib/sessionStore'
import { clearRunInProgressNotification, handleNotificationAction } from '../lib/push'
import { loadBatterySaver } from '../lib/batteryPrefs'
import { flushOutbox, loadOutbox, removeOutboxItem, type OutboxItem } from '../lib/offlineOutbox'
import { fetchWhoCanSee } from '../lib/familySharing'
import { intentFromPushData, type MobileIntent } from '../lib/deepLink'
import { livesInHousehold } from '../lib/household'
import type { ApiConfig } from '../lib/types'
import type { Connectivity } from '../lib/useConnectivity'
import type { ModelChoice } from '../components/ModelPicker'
import type { useSessions } from '../state/SessionContext'
import type { useStream } from '../state/StreamContext'

const MEMBER_CHOICES: ModelChoice[] = [
  { model: 'standard', providerChoice: '', label: 'Standard' },
  { model: 'pro', providerChoice: '', label: 'Pro' },
]
const OWNER_DEFAULT: ModelChoice = { model: '', providerChoice: 'deepseek', label: 'V4 Flash' }

type Setter<T> = Dispatch<SetStateAction<T>>
interface ChatLifecycleArgs {
  config: ApiConfig | null
  sessions: ReturnType<typeof useSessions>
  stream: ReturnType<typeof useStream>
  setChanging?: Setter<boolean>
  routed?: MutableRefObject<boolean>
  routeIntent: (intent: MobileIntent | null) => void
  connectivity: Connectivity
  art: 'chat' | 'code'
  kodeTilstand: boolean
  onSkiftFlade?: (tilKode: boolean) => void
  setOutboxCount: Setter<number>
  setDisplayName: Setter<string>
  setIsOwner: Setter<boolean>
  setInHousehold: Setter<boolean>
  setModelChoices: Setter<ModelChoice[]>
  setWs: Setter<{ kind: 'container' | 'workstation'; root: string }>
  setAppState: Setter<AppStateStatus>
  setBatterySaver: Setter<boolean>
  setServerBusy: Setter<boolean>
  setActiveRunId: Setter<string>
  serverBusy: boolean
  activeRunId: string
  serverBusyRef: MutableRefObject<boolean>
  pollSidRef: MutableRefObject<string | null>
  policy: { activeRunPollMs: number }
}

export function useChatLifecycle({
  config, sessions, stream, routeIntent, routed, setChanging, connectivity, art, kodeTilstand, onSkiftFlade,
  setOutboxCount, setDisplayName, setIsOwner, setInHousehold, setModelChoices, setWs,
  setAppState, setBatterySaver, setServerBusy, setActiveRunId, serverBusy, activeRunId,
  serverBusyRef, pollSidRef, policy,
}: ChatLifecycleArgs): void {
  const didRestore = useRef(false)
  // Notifikations-tap → åbn den relevante samtale (dyb-link). Dækker både tap
  // mens appen er åben (onForegroundEvent) og koldstart fra en notifikation
  const intentHandler = useRef(routeIntent)
  intentHandler.current = routeIntent
  // (getInitialNotification). session_id kommer fra den data-only FCM-besked.
  useEffect(() => {
    if (!config) return
    let cancelled = false
    const unsub = notifee.onForegroundEvent(({ type, detail }) => {
      if (type === EventType.PRESS) {
        intentHandler.current(intentFromPushData(detail.notification?.data as Record<string, unknown> | undefined))
      }
      // Direct Reply mens appen er i forgrunden (bruger trækker shade ned).
      if (type === EventType.ACTION_PRESS && config) {
        void handleNotificationAction(config, detail).then((result) => {
          if (result === 'open') intentHandler.current(intentFromPushData(detail.notification?.data as Record<string, unknown> | undefined))
        })
      }
    })
    void notifee.getInitialNotification().then((n) => {
      if (!cancelled) {
        intentHandler.current(intentFromPushData(n?.notification?.data as Record<string, unknown> | undefined))
      }
    })
    return () => {
      cancelled = true
      unsub()
    }
  }, [config])

  useEffect(() => {
    let cancelled = false
    if (!config) return
    const refresh = () => { void loadOutbox(config).then((items) => { if (!cancelled) setOutboxCount(items.length) }) }
    refresh()
    const id = setInterval(refresh, 5000)
    return () => { cancelled = true; clearInterval(id) }
  }, [config])

  useEffect(() => {
    if (!config || connectivity !== 'connected') return
    let cancelled = false
    // Levering kraever kvittering: en chat-besked er foerst leveret naar
    // serveren har givet run-id (onAccepted). Uden det fjernede flush posten
    // i samme tick som afsendelsen, og en tur der fejlede bagefter tabte
    // beskeden tavst. Timeout = stadig i koeen, ikke tabt.
    const lever = async (item: OutboxItem): Promise<void> => {
      if (item.kind === 'chat_message' && item.sharing) {
        // Generationskontrol umiddelbart foer afsendelse: er delingen
        // tilbagekaldt (nyere generation/revoked), sendes posten ikke.
        const aktuel = await fetchWhoCanSee(config, item.sharing.itemId)
        if (aktuel.revoked_at || (aktuel.generation ?? 0) > item.sharing.generation) {
          await removeOutboxItem(item.id, config)
          return
        }
      }
      if (item.kind === 'chat_message') {
        await new Promise<void>((resolve, reject) => {
          const timer = setTimeout(
            () => reject(new Error('Kvittering mangler. Beskeden bliver i køen.')),
            30000,
          )
          stream.send(config, item.sessionId, item.text, {
            ...item.controls,
            attachmentIds: item.attachmentIds,
            attachmentBlocks: item.attachmentBlocks,
            onAccepted: () => { clearTimeout(timer); resolve() },
            onRejected: (error) => { clearTimeout(timer); reject(error) },
          })
        })
      } else if (item.kind === 'approval_action') {
        if (item.action === 'approve') {
          // Approval-id'er deles mellem chat/work; endpointet er serverens sandhed.
          const { approveTool } = await import('../lib/apiClient')
          await approveTool(config, item.approvalId)
        } else {
          await denyTool(config, item.approvalId)
        }
      } else if (item.kind === 'run_action' && item.action === 'stop') {
        await cancelRunById(config, item.runId)
      }
    }
    const flush = async () => {
      const resultat = await flushOutbox(lever, () => cancelled, config)
      if (!cancelled) setOutboxCount(resultat.tilbage)
    }
    void flush().catch(() => { /* Keep the queue intact and retry on reconnect. */ })
    return () => { cancelled = true }
  }, [config, connectivity])

  useEffect(() => {
    if (!config) return
    const initialList = sessions.refresh(config, art).catch(() => null)
    whoami(config)
      .then((me) => {
        setDisplayName(me.display_name || 'Jarvis')
        setIsOwner(me.role === 'owner')
        // Arkiv-indgangen følger HUSSTANDEN, ikke owner-rollen: Michelle bor
        // her og deler det rum Jarvis sanser. Serveren er stadig den ægte
        // grænse — dette skjuler bare en indgang der allerede er lukket.
        setInHousehold(livesInHousehold(me))
        if (me.role === 'owner') {
          // Owner: hele paletten (deepseek-default forrest).
          getModelOptions(config)
            .then((opts) => {
              const choices = [OWNER_DEFAULT, ...opts.map((o) => ({ model: o.model, providerChoice: o.provider, label: o.label }))]
              setModelChoices(choices)
            })
            .catch(() => {
              setModelChoices([OWNER_DEFAULT])
            })
        } else {
          // Member/guest: låst til Standard/Pro.
          setModelChoices(MEMBER_CHOICES)
        }
      })
      .catch(() => undefined)
    // Gendan den session brugeren sidst var i — OG den flade den hørte til.
    //
    // Fladen gendannes FØRST. Bjørn 12/9-2026: «appen glemmer code mode så
    // starter den stadig op i chat mode med en code session loaded». Sætter
    // man sessionen først, står man et øjeblik i chat-fladen med en
    // code-samtale og en chat-liste — præcis den modstrid han beskrev.
    if (!didRestore.current) {
      didRestore.current = true
      loadLastSession(kodeTilstand).then(async (plads) => {
        const rows = kodeTilstand ? await initialList : null
        if (routed?.current || forrigeArt.current !== art) return
        if (!plads && rows?.[0]) plads = { id: rows[0].id, kode: true }
        if (!plads) return
        if (plads.kode !== null && plads.kode !== kodeTilstand) onSkiftFlade?.(plads.kode)
        sessions.select(config, plads.id)
          .then((s) => {
            if (routed?.current || forrigeArt.current !== art) return
            // Sessionen baerer det workspace desk sidst brugte. Uden det ville
            // headeren vise «repo» for en samtale der i virkeligheden koerer
            // paa Bjoerns egen computer.
            if (s.workspace_kind && s.workspace_root) {
              setWs({ kind: s.workspace_kind, root: s.workspace_root })
            }
            // KUN når fladen er UVIST spørger vi samtalen. Er den gemt, er den
            // brugerens eget valg, og det må ikke overskrives: skifter man
            // bevidst til chat med en code-samtale åben og lukker appen, skal
            // den åbne i chat igen — ikke hoppe tilbage til code.
            //
            // Uvist sker kun én gang pr. installation: nøglen fra før fladen
            // blev husket indeholder kun et id. Netop dér ville en code-samtale
            // lande i chat-fladen, som er det Bjørn beskrev.
            if (plads.kode === null) onSkiftFlade?.(s.kind === 'code')
          })
          .catch(() => undefined)
      })
    }
  }, [config])

  // Skift af flade henter listen om OG tager den rigtige samtale med.
  //
  // Bjørn 18/10-2026: «hvis jeg skifter fra code mode til chat mode skifter
  // chatview ikk til enten den sidste aktive session i chat mode eller ny chat
  // skærmen». Effekten hentede kun listen — `activeId` stod urørt, så man blev
  // i den samtale man kom fra, nu vist i den forkerte flade.
  //
  // Samme løsning som desk: den man FORLADER gemmes under sin egen flade, og
  // den nye flade åbner sin egen huskede samtale — eller en ny chat. Samtalen
  // slås op i listen, så en slettet samtale ikke genopstår som en tom flade.
  //
  // Foerste gang springes over - effekten ovenfor har lige hentet.
  const forrigeArt = useRef(art)
  const changing = useRef(false)
  useEffect(() => {
    if (forrigeArt.current === art || !config) return
    const forrige = forrigeArt.current
    forrigeArt.current = art
    // A deep link has already selected the destination. Never write its ID
    // into the old slot or replace it with a previous session.
    if (sessions.activeSession?.kind === art) {
      void sessions.refresh(config, art).catch(() => undefined)
      return
    }
    const forladt = sessions.activeId
    if (forladt) void saveLastSession(forladt, forrige === 'code')
    // Unbind the old session before async selection. Never write its ID
    // into the other mode's slot while that slot is being loaded.
    changing.current = true
    let cancelled = false
    sessions.newChat()
    setChanging?.(true)
    void (async () => {
      const liste = await sessions.refresh(config, art).catch(() => null)
      const plads = await loadLastSession(art === 'code')
      if (cancelled) return
      if (plads && (liste ?? []).some((s) => s.id === plads.id)) {
        await sessions.select(config, plads.id).catch(() => undefined)
      } else if (art === 'code' && !plads && liste?.[0]) {
        await sessions.select(config, liste[0].id).catch(() => undefined)
      } else if (art === 'code' && plads) {
        // A missing entry may be revoked or archived. Only its own GET
        // settles that, and a different session must never inherit the draft.
        await sessions.select(config, plads.id).catch(() => undefined)
      }
    })().catch(() => undefined).finally(() => {
      if (!cancelled) {
        changing.current = false
        setChanging?.(false)
      }
    })
    return () => { cancelled = true }
  }, [art, config])

  useEffect(() => {
    if (!changing.current && sessions.activeId && (!sessions.activeSession?.kind || sessions.activeSession.kind === art)) void saveLastSession(sessions.activeId, kodeTilstand)
  }, [sessions.activeId, kodeTilstand])

  const selected = sessions.activeSession
  useEffect(() => {
    setWs({ kind: selected?.workspace_kind || 'container', root: selected?.workspace_root || 'repo' })
  }, [sessions.activeId, selected?.workspace_kind, selected?.workspace_root])

  // Stream dør når appen baggrunder (Android dræber SSE), men kørslen fortsætter
  // server-side. Når appen kommer tilbage i forgrunden, gen-synkroniserer vi den
  // aktive session så svaret der blev færdigt mens man var væk, dukker op.
  // En «Jarvis arbejder» fra en TIDLIGERE udgave sidder fast: den var
  // `ongoing: true, autoCancel: false`, saa den kan hverken swipes vaek eller
  // udloebe. Vi viser den ikke laengere, men den forsvinder foerst naar nogen
  // annullerer den — og det gjorde vi kun ved retur til forgrunden. Ryddes
  // derfor ogsaa ved opstart, saa en koldstart efter opdateringen goer det af
  // med den. Er der ingen, er kaldet en no-op.
  useEffect(() => { void clearRunInProgressNotification() }, [])

  const appStateRef = useRef(AppState.currentState)
  useEffect(() => {
    const sub = AppState.addEventListener('change', (next) => {
      const prev = appStateRef.current
      appStateRef.current = next
      setAppState(next)
      if (next.match(/inactive|background/) && (stream.state.status === 'working' || serverBusy)) {
        // INGEN notifikation her. Den sagde «Du kan lukke skærmen. Runnet
        // fortsætter på serveren» hver gang man forlod appen midt i et svar —
        // og fordi den var `ongoing`, kunne den ikke swipes væk. Bjørn
        // 28/9-2026: «den skal væk». Han havde to stablet på låseskærmen.
        //
        // Selve frakoblingen bliver: streamen dør alligevel når Android
        // baggrunder appen, og `genoptagKoerende` kobler på igen ved retur.
        stream.detachForBackground()
      }
      if (prev.match(/inactive|background/) && next === 'active' && config && sessions.activeId) {
        void clearRunInProgressNotification()
        void loadBatterySaver().then(setBatterySaver)
        // KOBL PAA IGEN hvis runnet stadig kører. Det her manglede: linjen
        // nedenfor henter BESKEDER, og det dækker et run der blev færdigt mens
        // man var væk. Var det stadig i gang, var der ingen live-vej tilbage —
        // turen så død ud indtil man lukkede appen helt og startede forfra.
        stream.genoptagKoerende(config)
        // Poll-kanten skal kunne fyre igen ved retur (16/9-2026). `follow`
        // startes kun paa kanten ledig → travl, og maerket overlevede
        // baggrunden: kom man tilbage til et run der stadig koerte, saa pollen
        // travl → travl og koblede aldrig paa. Koldstart virkede, fordi en ny
        // app starter paa «ledig». Nu starter en retur det samme sted.
        //
        // Nulstilles HER og ikke ved baggrund: pollens ekstra tick naar
        // politikken skifter ville ellers starte `follow` i baggrunden. Og
        // EFTER genoptagelsen: lykkedes den, er `follow` en no-op (den roerer
        // aldrig en aktiv forbindelse); var der intet gemt, kobler den paa.
        serverBusyRef.current = false
        // Gen-synkronisér: A3 lader runnet køre færdigt server-side mens appen er
        // i baggrunden → ved retur henter vi sessionen så det færdige svar vises.
        // Begge dele: den ene dækker "blev færdig", den anden "kører endnu".
        sessions.select(config, sessions.activeId).catch(() => undefined)
      }
    })
    return () => sub.remove()
  }, [config, sessions.activeId, stream, serverBusy, activeRunId])

  // Samtaleskift: stroemmen tilhoerer den samtale den blev startet i (17/9-2026).
  // Uden dette viste en ny samtale den forriges live-svar og stod paa
  // «arbejder». Server-runnet koerer videre; gaar man tilbage, kobler pollen
  // paa igen ad samme vej som koldstart.
  useEffect(() => {
    stream.forladSession(sessions.activeId ?? null)
  }, [sessions.activeId])  // eslint-disable-line react-hooks/exhaustive-deps

  // Poll server-side run-status for den aktive session (delt sandhed). Mens et
  // run kører: vis "arbejder" (composeren blokerer send → ingen nudge-swallow).
  // Når det skifter fra kørende→færdig: hent sessionen så svaret dukker op (også
  // svar startet på en anden enhed / efter baggrund). Rører ALDRIG send-streamens
  // state (modsat den fjernede follow-subscription).
  useEffect(() => {
    if (!config || !sessions.activeId) {
      setServerBusy(false)
      serverBusyRef.current = false
      return
    }
    const sid = sessions.activeId
    // Ny samtale: kanten skal kunne fyre for DEN. Maerket var den forrige
    // samtales «travl», og saa koblede pollen aldrig paa et run i den nye.
    if (pollSidRef.current !== sid) {
      pollSidRef.current = sid
      serverBusyRef.current = false
    }
    let cancelled = false
    const tick = async () => {
      try {
        const runs = await getActiveRunSnapshot(config)
        if (cancelled) return
        const match = runs.find((r) => r.sessionId === sid)
        const busy = Boolean(match)
        const was = serverBusyRef.current
        serverBusyRef.current = busy
        setServerBusy(busy)
        setActiveRunId(match?.runId ?? '')
        // Hvert run-id er en ny strøm, også når sessionen aldrig nåede at se
        // ledig ud mellem et afbrudt run og Løkkens fortsættelse. follow()
        // dedup'er samme run og prøver igen hvis en passiv SSE er faldet af.
        if (busy) stream.follow(config, sid, match?.runId)
        // kørende → færdig: svaret er nu persisteret → hent det ind (+ stop attach).
        if (was && !busy) {
          stream.stopFollow()
          sessions.select(config, sid, true).catch(() => undefined)
        }
      } catch {
        /* behold sidste — ingen flicker ved netværks-blip */
      }
    }
    void tick()
    const id = policy.activeRunPollMs > 0 ? setInterval(() => void tick(), policy.activeRunPollMs) : null
    return () => {
      cancelled = true
      if (id) clearInterval(id)
    }
  }, [config, sessions.activeId, policy.activeRunPollMs])

}
