import { useCallback, useEffect, useRef, useState } from 'react'
import { ActivityIndicator, AppState, BackHandler, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native'
import type { AppStateStatus } from 'react-native'
import { SegmentedControl } from '../components/SegmentedControl'
import { ErrorBanner } from '../components/ErrorBanner'
import { tokens } from '../theme/tokens'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { useAuth } from '../state/AuthContext'
import { approveRequest, approveToolIntent, fetchApprovals, fetchRuns, pendingApprovals } from '../lib/mcClient'
import { taelOpgaverDerKalder } from '../lib/opgaveBadge'
import { isCapability, isToolIntent } from '../lib/mcTypes'
import type { Approval, McRun } from '../lib/mcTypes'
import { WorkTaskCard } from '../components/WorkTaskCard'
import { grupperArbejde } from '../lib/arbejdeTilstand'
import { TaskThreadScreen } from './TaskThreadScreen'
import { WorkApprovalCard } from '../components/WorkApprovalCard'
import { ThoughtsList } from '../components/ThoughtsList'
import { fetchThoughts, type Thought } from '../lib/companionClient'
import { WorkDecisionCard } from '../components/WorkDecisionCard'
import { actOnDecision, fetchDecisions, type Decision, type DecisionAction } from '../lib/decisionsApi'
import { fetchOperatorChannel, lukOperatorChannel, timerTilbage, type OperatorChannel } from '../lib/workbenchApi'
import { WorkReviewCard } from '../components/WorkReviewCard'
import { fetchWorkReviews, type WorkReview } from '../lib/workReviewApi'
import { NewWorkTaskSheet, type NewWorkMode } from '../components/NewWorkTaskSheet'
import { useSessions } from '../state/SessionContext'
import { startStream, type StreamControl } from '../lib/streamClient'
import type { ApiConfig } from '../lib/types'
import { cancelRunById, createSession, steerRun } from '../lib/apiClient'
import { JobsPanel } from '../components/JobsPanel'

export type WorkTab = 'tasks' | 'approve' | 'review' | 'new'

interface Props {
  active?: boolean
  onExit?: () => void
  onJobsClose?: () => void
  /** Plads til den svævende header. Måles i App og gives videre — et fast tal
      ville tie stille næste gang bjælken skifter højde. */
  topInset?: number
  /** Stiger når brugeren trykker sync i TopBar. */
  syncSignal?: number
  /** Løftes til AppBody så Arbejde-segmentet kan bære en prik. */
  onPendingCount?: (count: number) => void
  /** Kaldes når en sync-udløst hentning er færdig. */
  onSyncDone?: () => void
  /** Fane der skal åbnes udefra — fx når et approval-push tappes. */
  focusTab?: WorkTab
  /** Tæller op ved hvert tap, så gentagne pushes også virker. */
  focusSignal?: number
  /** Stiger når «Baggrundsjobs» vælges i tre-prik menuen. Jobs bor her. */
  jobsSignal?: number
}

// 4 s gav ~75 kald/min fra denne skaerm alene (5 endpoints pr. runde) — og
// API'ets loft er 120/60 s pr. IP. Maalt 23/10-2026: 372 stk 429 fra
// mobil-IP'en. En arbejdsliste behoever ikke 4 s; 15 s ligger sikkert under
// loftet og er stadig hurtigt nok til at en godkendelse dukker op.
export const POLL_MS = 15000

/**
 * Polling tikker kun naar appen er synlig.
 *
 * Egen funktion fordi den er den ene beslutning testen kan maale praecist:
 * en skjult app skal ikke hente noget som helst. `inactive` taeles som
 * skjult — det er iOS' tilstand under app-skift og kontrolcenter.
 */
export function skalPolle(appState: AppStateStatus): boolean {
  return appState === 'active'
}

/**
 * Hvor mange ting venter reelt på et svar.
 *
 * Livsprojekter tælles IKKE med. De har ligget der i månedsvis og kan kun
 * «lægges fra sig» — tælles de med, står prikken tændt for altid, og en prik
 * der aldrig går væk holder op med at betyde noget. Godkendelser blokerer et
 * kørende run; initiativer er spørgsmål han venter svar på. Kun de to haster.
 */
export function tælVentende(pendingApprovals: number, decisions: Decision[]): number {
  return pendingApprovals + decisions.filter((d) => d.kind === 'initiative').length
}

export function tælReviewVentende(reviews: WorkReview[]): number {
  return reviews.filter((r) => r.status === 'running').length
}

// Arbejde må ikke skifte den aktive chat, overtage dens kladde eller afbryde
// et svar fra Desk. Åbn en separat Cowork-strøm, indtil serveren kvitterer.
// Derefter fortsætter opgaven på serveren og følges under Opgaver.
export async function startWorkTask(config: ApiConfig, prompt: string, signal: AbortSignal) {
  const session = await createSession(config, 'Ny opgave', 'chat')
  if (signal.aborted) return
  if (!session.id || session.kind === 'code') throw new Error('Kunne ikke åbne en ny opgavesamtale')
  let control: StreamControl | undefined
  let cancel: () => void = () => {}
  try {
    await new Promise<void>((resolve, reject) => {
      cancel = () => reject(new Error('Kontoen er ændret'))
      signal.addEventListener('abort', cancel)
      control = startStream({ config, sessionId: session.id, message: prompt, mode: 'cowork' }, {
        onEvent: () => {}, // Ingen beskeder fra opgaven i den aktive samtale.
        onRunId: id => { if (id && id !== 'skipped') resolve() },
        onError: reject,
        onComplete: () => reject(new Error('Opgaven blev ikke bekræftet. Tjek Opgaver før du prøver igen.')),
      })
    })
  } finally {
    signal.removeEventListener('abort', cancel)
    control?.abort()
  }
}

/**
 * Arbejde-rummet: Tasks (hvad Jarvis laver) og Approve (hvad der venter på Bjørn).
 *
 * State bor på serveren — skærmen abonnerer, den ejer intet. Taber telefonen
 * forbindelsen, dør intet.
 */
export function WorkScreen({ active, onExit, onJobsClose, topInset = 72, syncSignal = 0, focusTab, focusSignal = 0,
                            jobsSignal = 0, onPendingCount, onSyncDone }: Props) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const { config } = useAuth()
  const sessions = useSessions()
  const [tab, setTab] = useState<WorkTab>('tasks')
  // R6: dykke-niveauet. null = listen; et run = traaden ovenpaa.
  const [aabenOpgave, setAabenOpgave] = useState<McRun | null>(null)

  // Et approval-push skal lande i GODKEND, ikke bare i rummet (6/9-2026).
  // Før satte App kun mode='arbejde', så man landede på Opgaver og skulle
  // selv finde fanen — netop det spec'en siger tappet skal spare én for.
  // `focusSignal` tæller op ved hvert tap, så to pushes i træk begge virker;
  // uden det ville en fane man selv havde skiftet væk fra aldrig komme igen.
  useEffect(() => {
    if (focusSignal > 0 && focusTab) {
      setJobsAaben(false)
      setAabenOpgave(null)
      setTab(focusTab)
    }
  }, [focusSignal, focusTab])
  const [jobsAaben, setJobsAaben] = useState(false)
  useEffect(() => { if (jobsSignal > 0) setJobsAaben(true) }, [jobsSignal])
  useEffect(() => {
    if (!active || !onExit) return
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (aabenOpgave) setAabenOpgave(null)
      else onExit()
      return true
    })
    return () => sub.remove()
  }, [active, onExit, aabenOpgave])
  const [runs, setRuns] = useState<McRun[]>([])
  const [approvals, setApprovals] = useState<Approval[]>([])
  // En fejl baerer sin EGEN overskrift (6/9-2026). Banneret havde en fast
  // titel — «Kunne ikke hente arbejde» — uanset hvad der fejlede, og en
  // «Prøv igen» der altid genhentede listen. En mislykket GODKENDELSE blev
  // saaledes vist som en hente-fejl med en kur der ikke roerte problemet.
  // Set live under E2E-proeven: approve gav HTTP 409, og skaermen sagde at
  // den ikke kunne hente arbejde.
  const [error, setError] = useState<{ titel: string; detalje: string } | null>(null)
  const [loading, setLoading] = useState(true)
  const [tick, setTick] = useState(0)
  // Skærmen maa kun polle naar appen er synlig. Foer 23/10-2026 koerte
  // setInterval videre i lommen — samme kadence som naar skaermen var aaben.
  // Lat initializer med vilje: `useState(AppState.currentState)` evaluerer
  // argumentet ved HVER render, og react-native eksponerer AppState som en
  // lazy getter der kaster hvis den rammes efter en teardown. Refs initialiseres
  // fra state, saa getteren kun roeres én gang pr. mount.
  const [appState, setAppState] = useState<AppStateStatus>(() => AppState.currentState)
  const appStateRef = useRef<AppStateStatus>(appState)
  const [busyId, setBusyId] = useState<string | null>(null)
  // Jarvis' egne initiativer. Fejler kaldet, står listen tom frem for at vise
  // en fejl — hans tanker er ikke noget rummet KRÆVER for at fungere.
  const [thoughts, setThoughts] = useState<Thought[]>([])
  useEffect(() => {
    if (!config || active === false) return
    let cancelled = false
    void fetchThoughts(config).then((t) => { if (!cancelled) setThoughts(t) })
    return () => { cancelled = true }
  }, [config, tick, active])
  // Sprunget over = lokal afvisning. Serveren har ingen 'denied'-status for
  // capability-requests, så kortet forbliver pending server-side. Den
  // asynkrone model gør at intet run blokerer imens.
  const [skipped, setSkipped] = useState<string[]>([])
  // Jarvis' egne spørgsmål. Som tankerne: fejler kaldet, står listen tom frem
  // for at lægge en fejlbjælke over de godkendelser der FAKTISK blokerer et run.
  const [decisions, setDecisions] = useState<Decision[]>([])
  const [ubesvarede, setUbesvarede] = useState(0)
  const [reviews, setReviews] = useState<WorkReview[]>([])
  const [startingTask, setStartingTask] = useState(false)
  const pendingStart = useRef<AbortController | null>(null)
  useEffect(() => () => { pendingStart.current?.abort() }, [config])
  // Operator-kanalen (6/9-2026). Er den åben, kører bash på Bjørns EGEN maskine
  // uden godkendelse pr. kald. Telefonen er dér man opdager at man glemte at
  // lukke den — derfor står den øverst, ikke i indstillinger.
  const [kanal, setKanal] = useState<OperatorChannel | null>(null)

  const generation = useRef(0)
  const visibleSession = active === false ? null : sessions.activeId
  const load = useCallback(async () => {
    if (!config) return
    const ticket = ++generation.current
    const live = () => generation.current === ticket
    // Keep approval badges current while chatting, but skip task history,
    // reviews and operator status until the pane is actually visible.
    const details = active === false ? null : Promise.all([
      fetchRuns(config, 20),
      fetchWorkReviews(config).catch(() => []),
      fetchOperatorChannel(config, visibleSession ?? undefined).catch(() => null),
    ]).then(([r, rev, channel]) => {
      if (!live()) return
      setReviews(rev)
      setKanal(channel)
      const merged = [r.active_run, ...r.recent_runs].filter((x): x is McRun => Boolean(x))
      const seen = new Set<string>()
      setRuns(merged.filter((x) => (seen.has(x.run_id) ? false : (seen.add(x.run_id), true))))
    })
    try {
      const badge = Promise.all([fetchApprovals(config, 20), fetchDecisions(config).catch(() => null)])
        .then(([a, d]) => {
          if (!live()) return
          if (d) {
            setDecisions(d.items)
            setUbesvarede(d.expiredUnanswered)
          }
          setApprovals(a.requests)
        })
      await Promise.all([badge, details])
      if (live()) setError(null)
    } catch (e) {
      if (live()) setError({ titel: 'Kunne ikke hente arbejde',
                 detalje: e instanceof Error ? e.message : 'Ukendt fejl' })
    } finally {
      if (live() && active !== false) setLoading(false)
    }
  }, [config, active, visibleSession])

  useEffect(() => {
    void load().finally(() => {
      if (syncSignal > 0) onSyncDone?.()
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, syncSignal, tick])

  useEffect(() => {
    const sub = AppState.addEventListener('change', (next) => {
      const prev = appStateRef.current
      appStateRef.current = next
      setAppState(next)
      // Retur til forgrunden: hent straks, saa listen ikke staar POLL_MS bagud.
      if (/inactive|background/.test(prev) && next === 'active') setTick((t) => t + 1)
    })
    return () => sub.remove()
  }, [])

  useEffect(() => {
    // Skjult app = ingen kald. Det er denne gren der fjerner 429-floden:
    // telefonen laa i lommen og pollede som om den var paa skaermen.
    if (!skalPolle(appState)) return
    const id = setInterval(() => setTick((t) => t + 1), POLL_MS)
    return () => clearInterval(id)
  }, [appState])

  const pending = pendingApprovals(approvals).filter((a) => !skipped.includes(a.request_id))

  const onApprove = useCallback(
    async (a: Approval) => {
      if (!config) return
      setBusyId(a.request_id)
      try {
        // De to systemer har hver sit endpoint — diskriminanten afgør hvilket.
        if (isToolIntent(a)) {
          await approveToolIntent(config)
        } else {
          await approveRequest(config, a.request_id)
        }
        await load()
      } catch (e) {
        setError({ titel: 'Godkendelsen gik ikke igennem',
                   detalje: e instanceof Error ? e.message : 'Ukendt fejl' })
      } finally {
        setBusyId(null)
      }
    },
    [config, load]
  )

  const onDecide = useCallback(
    async (d: Decision, action: DecisionAction) => {
      if (!config) return
      setBusyId(d.id)
      // Fjern kortet med det samme. Serveren er stadig sandheden — næste load
      // henter listen igen — men et kort der bliver stående efter et tryk
      // føles som om trykket ikke landede.
      setDecisions((prev) => prev.filter((x) => x.id !== d.id))
      try {
        const res = await actOnDecision(config, d, action)
        if (!res.ok) setError({ titel: 'Kunne ikke svare på forslaget',
                                detalje: res.error || 'Ukendt fejl' })
        await load()
      } catch (e) {
        setError({ titel: 'Kunne ikke svare på forslaget',
                   detalje: e instanceof Error ? e.message : 'Ukendt fejl' })
        await load()
      } finally {
        setBusyId(null)
      }
    },
    [config, load]
  )

  const onSkip = useCallback((a: Approval) => {
    setSkipped((prev) => (prev.includes(a.request_id) ? prev : [...prev, a.request_id]))
  }, [])

  const onStartTask = useCallback(async (task: { prompt: string; mode: NewWorkMode }) => {
    if (!config || pendingStart.current || task.mode !== 'cowork') return
    const controller = new AbortController()
    pendingStart.current = controller
    setStartingTask(true)
    try {
      await startWorkTask(config, task.prompt, controller.signal)
      if (controller.signal.aborted) return
      setTab(current => current === 'new' ? 'tasks' : current)
      await load()
    } catch (e) {
      if (!controller.signal.aborted) setError({ titel: 'Kunne ikke starte opgaven',
        detalje: e instanceof Error ? e.message : 'Ukendt fejl' })
    } finally {
      pendingStart.current = null
      setStartingTask(false)
    }
  }, [config, load])

  const onSteerRun = useCallback(async (run: McRun, content: string) => {
    if (!config) return
    setBusyId(run.run_id)
    try {
      await steerRun(config, run.run_id, content)
      await load()
    } catch (e) {
      setError({ titel: 'Kunne ikke styre opgaven',
                 detalje: e instanceof Error ? e.message : 'Ukendt fejl' })
    } finally {
      setBusyId(null)
    }
  }, [config, load])

  const onCancelRun = useCallback(async (run: McRun) => {
    if (!config) return
    setBusyId(run.run_id)
    try {
      await cancelRunById(config, run.run_id)
      await load()
    } catch (e) {
      setError({ titel: 'Kunne ikke stoppe opgaven',
                 detalje: e instanceof Error ? e.message : 'Ukendt fejl' })
    } finally {
      setBusyId(null)
    }
  }, [config, load])

  // Hvilke runs venter på Bjørn? Runnet selv har intet felt der siger
  // det — men en ventende capability-godkendelse bærer sit run_id.
  // Tool-intent-godkendelser har intet run_id, så de kan ikke knyttes
  // til et kort og bliver stående i Godkend-fanen alene.
  const venterRunIds = new Set(
    pending
      .filter(isCapability)
      .map((a) => a.run_id)
      .filter((id): id is string => Boolean(id))
  )
  const initiativer = decisions.filter((d) => d.kind === 'initiative')
  const projekter = decisions.filter((d) => d.kind === 'life_project')
  const venter = tælVentende(pending.length, decisions)

  useEffect(() => {
    onPendingCount?.(venter)
  }, [venter, onPendingCount])

  if (active === false && tab !== 'new') return null

  // Traaden ligger OVENPAA listen frem for at erstatte den: lukker man den,
  // staar man samme sted i listen som da man dykkede ned.
  if (aabenOpgave && !jobsAaben) {
    return (
      <TaskThreadScreen
        run={aabenOpgave}
        topInset={topInset}
        onClose={() => setAabenOpgave(null)}
      />
    )
  }

  return (
    <View style={[styles.root, { paddingTop: topInset }]}>
      {config ? (
        <JobsPanel aaben={jobsAaben} onClose={() => { setJobsAaben(false); onJobsClose?.() }} config={config} />
      ) : null}
      <View style={styles.subTabs}>
        <SegmentedControl<WorkTab>
          compact
          options={[
            // Prik naar der er noget man ikke selv satte i gang: en autonom tur,
            // eller en der stoppede undervejs. Samme kontrakt som Godkend —
            // prikken siger «se her», ikke «her findes data».
            { value: 'tasks', label: 'Opgaver', badge: taelOpgaverDerKalder(runs) > 0 },
            { value: 'approve', label: 'Godkend', badge: venter > 0 },
            { value: 'review', label: 'Ændringer', badge: tælReviewVentende(reviews) > 0 },
            { value: 'new', label: 'Ny' }
          ]}
          value={tab}
          onChange={setTab}
        />
      </View>

      {error ? (
        <ErrorBanner
          title={error.titel}
          detail={error.detalje}
          // «Prøv igen» genhenter listen — det giver kun mening naar det VAR
          // hentningen der fejlede. Ved en mislykket godkendelse kan man
          // lukke beskeden og trykke Godkend igen.
          actionLabel={error.titel.startsWith('Kunne ikke hente') ? 'Prøv igen' : undefined}
          onAction={error.titel.startsWith('Kunne ikke hente') ? () => void load() : undefined}
          onDismiss={() => setError(null)}
        />
      ) : null}

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator color={tokens.color.accent} />
        </View>
      ) : (
        <ScrollView contentContainerStyle={styles.list}>
          {/* Åben operator-kanal: øverst, over fanerne, uanset hvilken fane
              man står på. Den er ikke en indstilling man opsøger — det er en
              tilstand man skal falde over. */}
          {kanal?.open && (
            <View style={styles.kanalBanner}>
              <View style={styles.kanalTekst}>
                <Text style={styles.kanalTitel}>Operator-kanalen er åben</Text>
                <Text style={styles.kanalUnder}>
                  Jarvis kører kommandoer på din maskine uden at spørge hver gang.
                  Lukker af sig selv om ca. {timerTilbage(kanal)} t.
                </Text>
              </View>
              <Pressable
                accessibilityRole="button"
                style={styles.kanalKnap}
                onPress={() => {
                  if (!config) return
                  void lukOperatorChannel(config, sessions.activeId ?? undefined)
                    .then(setKanal)
                    // Fejlen blev slugt før (målt 7/10-2026): et afvist kald så
                    // ud som om knappen virkede, mens kanalen stod åben på
                    // Bjørns maskine. Den er en sikkerhedsflade — den skal sige
                    // fra, ikke tie.
                    .catch((e) => setError({
                      titel: 'Kunne ikke lukke kanalen',
                      detalje: e instanceof Error ? e.message : 'Ukendt fejl'
                    }))
                }}
              >
                <Text style={styles.kanalKnapTekst}>Luk</Text>
              </Pressable>
            </View>
          )}
          {tab === 'tasks' ? (
            <>
              <TasksView
                runs={runs}
                venterRunIds={venterRunIds}
                busyId={busyId}
                onSteer={onSteerRun}
                onCancel={onCancelRun}
                onOpen={setAabenOpgave}
              />
              {/* Jarvis' egne tanker hører til i Arbejde-rummet: det er dét rum
                  hvor noget venter på én, uden at det er en samtale. */}
              <Text style={styles.groupLabel}>Fra Jarvis</Text>
              <ThoughtsList items={thoughts} />
            </>
          ) : tab === 'approve' ? (
            <ApproveView
              approvals={pending}
              initiativer={initiativer}
              projekter={projekter}
              ubesvarede={ubesvarede}
              busyId={busyId}
              onApprove={(a) => void onApprove(a)}
              onSkip={onSkip}
              onDecide={(d, action) => void onDecide(d, action)}
            />
          ) : (
            tab === 'review' ? (
              <ReviewView reviews={reviews} />
            ) : (
              <NewTaskView busy={startingTask} onStart={onStartTask} />
            )
          )}
        </ScrollView>
      )}
    </View>
  )
}

function NewTaskView({
  busy,
  onStart
}: {
  busy: boolean
  onStart: (task: { prompt: string; mode: NewWorkMode }) => void
}) {
  return <NewWorkTaskSheet busy={busy} onSubmit={onStart} />
}

function ReviewView({ reviews }: { reviews: WorkReview[] }) {
  const styles = useStyles(makestyles)
  if (reviews.length === 0) {
    return <Text style={styles.empty}>Ingen ændringer til gennemgang.</Text>
  }
  return (
    <>
      <Text style={styles.groupLabel}>Kode og ændringer</Text>
      {reviews.map((r) => (
        <WorkReviewCard key={r.id} review={r} />
      ))}
    </>
  )
}

function TasksView({
  runs,
  venterRunIds,
  busyId,
  onSteer,
  onCancel,
  onOpen
}: {
  runs: McRun[]
  venterRunIds?: ReadonlySet<string>
  busyId?: string | null
  onSteer?: (run: McRun, content: string) => void
  onCancel?: (run: McRun) => void
  onOpen?: (run: McRun) => void
}) {
  const styles = useStyles(makestyles)
  if (runs.length === 0) {
    return <Text style={styles.empty}>Intet arbejde lige nu.</Text>
  }
  // Grupperet efter hvad der kræver et menneske først — venter på dig,
  // kører nu, fejlede — så intet af det drukner i afsluttede kort.
  // Før var der kun Aktive/Afsluttet, og et fejlet run lå i Afsluttet
  // mellem de færdige, som om det var gået godt.
  const grupper = grupperArbejde(runs, venterRunIds)
  return (
    <>
      {grupper.map((g) => (
        <View key={g.gruppe} style={styles.gruppe}>
          <Text style={styles.groupLabel}>{g.label}</Text>
          {g.runs.map((r) => (
            // OGSAA de afsluttede kan aabnes. Foer fik kun de aktive `onOpen`,
            // saa et faerdigt run var en blindgyde - og det er praecis dem man
            // vil kigge paa bagefter for at se om det gik godt. Styre/stop
            // hører kun til arbejde der stadig kører eller venter.
            <WorkTaskCard
              key={r.run_id}
              run={r}
              venterPaaDig={g.gruppe === 'venter'}
              busy={busyId === r.run_id}
              onSteer={g.gruppe === 'venter' || g.gruppe === 'koerer' ? onSteer : undefined}
              onCancel={g.gruppe === 'venter' || g.gruppe === 'koerer' ? onCancel : undefined}
              onOpen={onOpen}
            />
          ))}
        </View>
      ))}
    </>
  )
}

/**
 * Alt der venter på et ja eller et nej — uanset hvem der spørger.
 *
 * Runtimen spørger om lov til at handle; Jarvis spørger om lov til at ville
 * noget. For den der svarer er det samme handling, så de deler fane. De står i
 * hver sin gruppe, fordi hastværket er forskelligt: en godkendelse blokerer et
 * run lige nu, et forslag kan vente til i aften.
 */
function ApproveView({
  approvals,
  initiativer,
  projekter,
  ubesvarede,
  busyId,
  onApprove,
  onSkip,
  onDecide
}: {
  approvals: Approval[]
  initiativer: Decision[]
  projekter: Decision[]
  ubesvarede: number
  busyId: string | null
  onApprove: (a: Approval) => void
  onSkip: (a: Approval) => void
  onDecide: (d: Decision, action: DecisionAction) => void
}) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)

  if (approvals.length === 0 && initiativer.length === 0 && projekter.length === 0) {
    return <Text style={styles.empty}>Ingen ventende godkendelser.</Text>
  }

  return (
    <>
      {approvals.length > 0 ? (
        <>
          <Text style={styles.groupLabel}>Venter på dig</Text>
          {approvals.map((a) => (
            <WorkApprovalCard
              key={a.request_id}
              approval={a}
              busy={busyId === a.request_id}
              onApprove={onApprove}
              onSkip={onSkip}
            />
          ))}
        </>
      ) : null}

      {initiativer.length > 0 ? (
        <>
          <Text style={styles.groupLabel}>Han foreslår</Text>
          {initiativer.map((d) => (
            <WorkDecisionCard
              key={d.id}
              decision={d}
              busy={busyId === d.id}
              onAct={onDecide}
            />
          ))}
        </>
      ) : null}

      {projekter.length > 0 ? (
        <>
          <Text style={styles.groupLabel}>Det han arbejder hen imod</Text>
          {projekter.map((d) => (
            <WorkDecisionCard
              key={d.id}
              decision={d}
              busy={busyId === d.id}
              onAct={onDecide}
            />
          ))}
        </>
      ) : null}

      {/* Tallet der gør ondt. Det står til sidst og dæmpet — det er historie,
          ikke en opgave — men det står der, for det er hele grunden til at
          denne fane findes. */}
      {ubesvarede > 0 ? (
        <Text style={styles.ubesvarede}>
          {ubesvarede} tidligere forslag udløb uden svar.
        </Text>
      ) : null}
    </>
  )
}

const makestyles = (tokens: Theme) => StyleSheet.create({
  // Advarselsfarve, ikke accent: en åben kanal er en TILSTAND man skal opdage,
  // ikke en handling man inviteres til.
  kanalBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: tokens.spacing.md,
    padding: tokens.spacing.md,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    borderColor: tokens.color.warn,
    backgroundColor: tokens.color.bg1,
    marginBottom: tokens.spacing.sm,
  },
  kanalTekst: { flex: 1, gap: 2 },
  kanalTitel: { color: tokens.color.warn, fontSize: 14, fontWeight: '600' },
  kanalUnder: { color: tokens.color.fg3, fontSize: 12, lineHeight: 16 },
  kanalKnap: {
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.sm,
    borderRadius: tokens.radius.sm,
    borderWidth: 1,
    borderColor: tokens.color.warn,
  },
  kanalKnapTekst: { color: tokens.color.fg1, fontSize: 13, fontWeight: '600' },
  root: { flex: 1, backgroundColor: tokens.color.bg0 },
  subTabs: { paddingHorizontal: tokens.spacing.lg, paddingBottom: tokens.spacing.sm },
  list: { padding: tokens.spacing.lg, gap: tokens.spacing.md },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  gruppe: { gap: tokens.spacing.md },
  groupLabel: {
    color: tokens.color.fg3,
    fontSize: 11,
    fontWeight: '700',
    textTransform: 'uppercase',
    letterSpacing: 0.5,
    marginTop: tokens.spacing.sm
  },
  empty: { color: tokens.color.fg2, fontSize: 14, textAlign: 'center', marginTop: tokens.spacing.xl },
  ubesvarede: {
    color: tokens.color.fg3,
    fontSize: 12,
    textAlign: 'center',
    marginTop: tokens.spacing.md
  }
})
