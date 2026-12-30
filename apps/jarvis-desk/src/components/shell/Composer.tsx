import { useTurnTiming } from '../../hooks/useTurnTiming'
import type { TimingTicket } from '../../lib/turnTiming'
import { browserMarkText, DraftMark, type BrowserDraft, type BrowserMark } from '../browser/BrowserMark'
import { lineLabel, type PlanDraft } from '../../hooks/usePlanDraft'
import { memo, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowUp, ChevronDown, ChevronRight, FileText, ListChecks, Loader2, Mic, Paperclip, Plus, Puzzle, ShieldCheck, Square, X } from 'lucide-react'
import { JarvisRing } from './JarvisRing'
import { emojify } from '../../lib/emojify'
import { useDictation } from '../../hooks/useDictation'
import { ContextRing } from './ContextRing'
import { uploadAttachment, type ApiConfig } from '../../lib/api'
import {
  readThinkingMode, writeThinkingMode, draftKeyFor, type ThinkingMode,
} from '../../lib/composerPrefs'
import { PROV_KEY, MODEL_KEY } from '../../lib/composerPrefs'
import { usePersistedState } from '../../hooks/usePersistedState'
import { pasteStoreEnabled, shouldExternalizePaste } from '../../lib/pasteStore'
import { usePendingPastes } from '../../hooks/usePendingPastes'
import { pasteScopeFor } from '../../lib/pasteScope'
import { PASTE_SEND_BLOCKED, pasteChipLabel } from '../../lib/pasteLabels'
import { SettingsContext } from '../../contexts/SettingsContext'
import { usePermission } from '../../hooks/usePermission'
import { ProjektVaelger } from '../ProjektVaelger'
import { useFileMention } from '../../hooks/useFileMention'
import { useForslag } from '../../hooks/useForslag'
import { useSmalVisning } from '../../hooks/useSmalVisning'
import { erAcceptMellemrum, meldValg, type Forslag, type Valg } from '../../lib/forslag'
import { SideOpgaveDialog } from '../SideOpgaveDialog'

export interface SentAttachment { id: string; src?: string; name: string; isImage: boolean }

/** Navnene siger hvad man FAAR, ikke hvad flaget hedder. «Automatisk» er
 *  serverens adaptive valg (flaget hedder 'think'); de to andre er
 *  overstyringer den altid respekterer. */
const THINK_NAVN: Record<ThinkingMode, string> = {
  fast: 'Hurtig', think: 'Automatisk', deep: 'Dyb',
}
const THINK_KORT: Record<ThinkingMode, string> = {
  fast: 'Hurtig', think: 'Auto', deep: 'Dyb',
}
const THINK_HJAELP: Record<ThinkingMode, string> = {
  fast: 'Svar uden at taenke foerst — hurtigst.',
  think: 'Serveren vaelger selv ud fra hvad du spoerger om.',
  deep: 'Taenk grundigt igennem foer svaret — langsomst.',
}

/** En @-nævnt fil som STRUKTURERET reference. Serveren resolver `path` selv;
 *  `rel` er det brugeren ser i teksten. Rå `@rel` i beskeden er kun visning. */
export interface FilMention {
  path: string
  rel: string
}

export interface ComposerSendOpts {
  timing?: TimingTicket
  planMode: boolean
  /** Filer valgt via @ og stadig nævnt i den sendte tekst. Tom/udeladt = ingen. */
  mentions?: FilMention[]
  /** Projektet sessionen er bundet til (varig kontekst). */
  projectId?: string | null
  permission: 'ask' | 'trust'
  attachments: SentAttachment[]
  /** Rolle-bevidst routing: konkret model-id + provider-valg (owner-only). */
  model: string
  providerChoice: string
  /** Taenknings-effekt. 'think' = lad serveren vaelge; 'fast'/'deep' er
   *  eksplicitte overstyringer den ALTID respekterer. */
  thinkingMode: ThinkingMode
}

interface PendingAttachment {
  localId: string
  id?: string
  name: string
  src?: string
  isImage: boolean
  uploading: boolean
  error?: boolean
}

// Navnet siger hvad der sker; linjen under siger hvad det KOSTER (6/9-2026).
// Codex foreslog fire niveauer — Read only, Ask first, Trusted, Full access.
// Men serveren har præcis TO: `approval_mode == "trust"` sætter trust_all,
// alt andet spørger. Fire valg hvor to intet gør ville være værre end to
// ærlige, så det er konsekvensen der er gjort tydelig i stedet.
//
// «Farlige kommandoer blokeres stadig» er efterprøvet samme dag: destruktive
// kommandoer stoppes selv med trust_all (se test_bash_unified.py).
const PERMISSIONS: Array<{ key: 'ask' | 'trust'; label: string; hvad: string }> = [
  { key: 'ask', label: 'Spørg først',
    hvad: 'Jarvis beder om lov, før han ændrer noget' },
  { key: 'trust', label: 'Fuld adgang',
    hvad: 'Han handler uden at spørge. Farlige kommandoer blokeres stadig' },
]
// Permission-valget overlever genstart via PermissionContext (Bjørn: "fuld
// adgang" skal huskes). Provider/model-nøgler kommer fra composerPrefs.

// Besked-historik (pil op/ned genkalder tidligere sendte beskeder, shell-stil).
// localStorage-persisteret så den overlever reload/genstart. Ældst-først; nyest sidst.
export const COMPOSER_HISTORY_KEY = 'jarvis-desk:composerHistory'
const COMPOSER_HISTORY_MAX = 200
export function loadComposerHistory(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(COMPOSER_HISTORY_KEY) || '[]')
    return Array.isArray(v) ? (v as string[]) : []
  } catch { return [] }
}
export function pushComposerHistory(text: string): void {
  const t = (text || '').trim()
  if (!t) return
  try {
    const h = loadComposerHistory()
    if (h[h.length - 1] === t) return  // ingen dublet lige efter hinanden
    h.push(t)
    while (h.length > COMPOSER_HISTORY_MAX) h.shift()
    localStorage.setItem(COMPOSER_HISTORY_KEY, JSON.stringify(h))
  } catch { /* noop */ }
}

/** Memo'd input — isoleret fra forælderens re-renders. ChatView re-renderer på
 *  HVERT stream-token (contextTokens/blocks/elapsed), hvilket før nulstillede
 *  cursoren i en controlled <textarea> midt i indtastning ("som om to skriver",
 *  Bjørn 2026-06-13). memo + stabile (useCallback) handlers gør at stream-tickets
 *  IKKE re-renderer inputtet når teksten er uændret → cursoren bliver stående. */
const ComposerTextArea = memo(function ComposerTextArea({
  value, placeholder, onChange, onKeyDown, onPaste, inputRef,
}: {
  value: string
  placeholder: string
  onChange: (e: React.ChangeEvent<HTMLTextAreaElement>) => void
  onKeyDown: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void
  onPaste: (e: React.ClipboardEvent<HTMLTextAreaElement>) => void
  inputRef: React.RefObject<HTMLTextAreaElement | null>
}) {
  return (
    <textarea
      ref={inputRef}
      className="composer-input"
      rows={2}
      value={value}
      placeholder={placeholder}
      onChange={onChange}
      onKeyDown={onKeyDown}
      onPaste={onPaste}
    />
  )
})

/** Composer (Codex-stil): venstre [+] + permissions-dropdown; højre samlet
 *  model/tænkning-vælger, dikter-mic, send. [+]-menu folder opad med billeder/filer,
 *  planlægnings-toggle og plugins. Enter sender, Shift+Enter ny linje. */
export function Composer({
  streaming,
  onSend,
  onStop,
  config,
  getSessionId,
  showPermissions = true,
  showPlanMode = false,
  contextTokens = 0,
  onGauge,
  overheadTokens = 0,
  compactAt = 0,
  compacting = false,
  onManualCompact,
  visKontekstRing = true,
  isOwner = false,
  onOpenPrivacy,
  sessionId = null,
  onVoice,
  voiceSupported = false,
  indsaet,
  browserDraft,
  planDraft,
  draftKey = 'chat',
  footerSlot,
  visProjekter = false,
}: {
  streaming: boolean
  onSend: (text: string, opts: ComposerSendOpts) => void
  onStop?: () => void
  model: string
  config?: ApiConfig
  getSessionId: () => Promise<string>
  /** Den session der VISES lige nu — til auto-forslaget, som bygger på
   *  samtalen. Bevidst adskilt fra `getSessionId`, der OPRETTER en session
   *  hvis der ingen er: et forslag må aldrig føde en tom samtale. */
  sessionId?: string | null
  /** Start samtale-mode. Knappen til hoejre er en boelge naar feltet er tomt
   *  — som i mobilappen. Uden denne er den bare en doed send-knap. */
  onVoice?: () => void
  voiceSupported?: boolean
  /** Åbner Data & privatliv (Settings) fra disclaimer-linjen. */
  onOpenPrivacy?: () => void
  /** Permissions-dropdown vises kun hvor værktøjs-godkendelse er relevant
   *  (cowork/code). I ren chat mode er den skjult. Default true. */
  showPermissions?: boolean
  /** Plan mode findes kun på code-fladen; chat må ikke vise en kontrol som
   * serveren med vilje afviser. */
  showPlanMode?: boolean
  /** Context-ring (#9): tokens i konteksten + autocompact-tærskel. Ringen vises
   *  altid når compactAt > 0 (tom ved 0 tokens). */
  contextTokens?: number
  /**
   * Melder ringens tal op: {tokens, denominator}. Miljoe-feltet viste sit EGET
   * regnestykke — kumulative session-tokens delt med autocompact-taersklen
   * (80k) — mens ringen viste transcript-fyld delt med modellens rigtige vindue
   * (1M for deepseek). To tal, to naevnere, samme overskrift «Kontekst».
   * Én af dem maatte vaere forkert, og det var miljoe-feltets.
   *
   * Naevneren kan kun beregnes her, hvor provider og model er valgt — derfor
   * rapporteres den op frem for at blive regnet ud to steder. Ingen dobbelt
   * sandhed.
   */
  onGauge?: (g: { tokens: number; denominator: number; provider: string; model: string }) => void
  /** System-overhead (stabil prefix) — til tooltip'ens ægte total-tal. */
  overheadTokens?: number
  compactAt?: number
  /** Compaction kører i baggrunden. Undgå forslag og dobbelte kald, mens konteksten opdateres. */
  compacting?: boolean
  /** Sat → context-ringen bliver en knap der udløser manuel compaction (Claude-Code /compact). */
  onManualCompact?: () => void
  /**
   * Vis kontekst-ringen i hjørnet. Kun code mode (Bjørn 17/10-2026: «contekst
   * ringen i composer skal heller ikke vises i chat mode, kun i code mode»).
   * Standard `true`, så code-fladen ikke skal sende noget.
   */
  visKontekstRing?: boolean
  /** Owner ser provider-vælger + dynamisk model-liste; member ser kun Standard/Pro. */
  isOwner?: boolean
  /**
   * Læg en tekst i feltet udefra — fx den besked man lige spolede tilbage
   * fra (Claude Desktops «Cancel and edit message»). `n` skifter pr. gang,
   * så den samme tekst to gange også virker.
  */
  indsaet?: { tekst: string; n: number } | null
  /**
   * Ekstra indhold UNDER disclaimer-linjen. Bjørn 13/10-2026: badges hørte
   * ikke i header-båndet sammen med panel-knapperne — de er status, ikke
   * handling, og hører ved foden hvor resten af «om appen» står.
   */
  footerSlot?: ReactNode
  /** Vis projekt-vælgeren (binder sessionen til et projekt). Grenen bor HER, så
   *  en flade tænder den med én prop i stedet for at bygge sin egen. */
  visProjekter?: boolean
  /**
   * Hvilken flade kladden hører til (chat / code / cowork). Teksten gemmes i
   * localStorage under denne nøgle, så den overlever mode-skift og genstart.
   * Uden den delte chat og kode om samme kladde — en kode-tekst ville dukke op
   * i chatfeltet.
   */
  browserDraft?: BrowserDraft
  planDraft?: PlanDraft
  draftKey?: string
}) {
  // Kladden huskes pr. flade (Bjørn 4/10-2026): mode-skift unmounter denne
  // Composer, og uden persistens tog `useState('')` teksten med sig.
  const persistPrivateText = isOwner || Boolean((window as unknown as { jarvisDesk?: unknown }).jarvisDesk)
  const [text, setText, rydText] = usePersistedState<string>(draftKeyFor(draftKey), '', persistPrivateText)
  const memberHistory = useRef<string[]>([])
  // rel → absolut sti for filer valgt via @. Ref, ikke state: den læses kun ved send.
  const [projektId, setProjektId] = useState<string | null>(null)
  const mentionsRef = useRef<Map<string, string>>(new Map())
  useEffect(() => {
    if (indsaet) setText(indsaet.tekst)
  }, [indsaet?.n]) // eslint-disable-line react-hooks/exhaustive-deps
  const { take: takeTiming, begin: beginTiming, ...timing } = useTurnTiming(isOwner, config, sessionId, draftKey)
  const [menuOpen, setMenuOpen] = useState(false)
  const [permOpen, setPermOpen] = useState(false)
  const [planMode, setPlanMode] = useState(false)
  // `/side <opgave>`-kommandoen. `null` = boksen er lukket; en streng = den er
  // åben med den tekst der stod efter kommandoen.
  const [sideDialog, setSideDialog] = useState<string | null>(null)
  const { permission, setPermission } = usePermission()
  const [attachments, setAttachments] = useState<PendingAttachment[]>([])
  // Vent-og-send (Bjørn 27/9-2026). En upload der er i gang har endnu intet
  // `id`, og `doSend` filtrerer den derfor STILLE ud af `ready`. Beskeden gik
  // afsted uden vedhæftningen — uden en lyd. Målt i serverloggen: beskeden
  // «her» gik afsted 1 s efter upload-svaret med `attachments=[]`, så billedet
  // aldrig blev persisteret og forsvandt da serverens kopi overtog den
  // optimistiske besked. Nu holdes beskeden tilbage til uploaden har svar.
  const [venterPaaUpload, setVenterPaaUpload] = useState(false)
  const ventPaaUploadRef = useRef(false)
  // Mobilen bruger `text || att.length`; det samme her, saa en vedhaeftning
  // uden tekst stadig er «noget at sende» og ikke en boelge-knap.
  const [dragOver, setDragOver] = useState(false)
  // Paste-store (spec 2026-07-09 + local-first 2026-12-07): store pastes eksternaliseres og
  // vises som en fjernelig chip i stedet for en tekst-væg. Teksten ligger i det varige
  // `localPasteStore` (ikke i React-state) og overlever reload; serverreferencen er stadig den
  // kanoniske beskedværdi. Feature-flaget `pasteStoreEnabled()` er default ON (Bjørn 10/7);
  // slå fra med localStorage `jarvis-desk:pasteStoreEnabled` = '0'.
  // Identitet er VALGFRI (ingen SettingsProvider i isolerede tests): uden den er der intet
  // lager, og store pastes forbliver inline — indhold mistes aldrig.
  const pasteAuth = useContext(SettingsContext)?.auth ?? null
  const pastes = usePendingPastes({
    config,
    scope: pasteScopeFor(config?.apiBaseUrl, pasteAuth?.canonical_user_id || pasteAuth?.user_id),
    persist: persistPrivateText,
    draftKey: `paste:${draftKeyFor(draftKey)}`,
  })
  const {
    items: pasteItems, sendState: pasteSendState, references: pasteReferences, available: pasteAvailable,
    add: pasteAdd, remove: pasteRemove, syncAll: pasteSyncAll, retry: pasteRetry, markSent: pasteMarkSent,
  } = pastes
  const tomt = !browserDraft?.mark && !planDraft?.items.length && !text.trim() && attachments.length === 0 && pasteItems.length === 0
  const [pasteFejl, setPasteFejl] = useState<string | null>(null)
  const sendBegaeretRef = useRef(false)
  const markAtSend = useRef<BrowserMark | null>(null)
  const doSendRef = useRef<() => void>(() => { /* sat nedenfor */ })
  // Besked-historik: pil op/ned genkalder tidligere sendte beskeder (shell / Claude
  // Code-stil). histIdx=-1 → redigerer draft; 0..N-1 → indeks i historikken (localStorage-
  // persisteret så den overlever reload). histDraft gemmer draften mens man navigerer.
  const [histIdx, setHistIdx] = useState(-1)
  const histDraftRef = useRef('')
  // Rolle-bevidst model/provider-valg. Owner: provChoice + konkret model.
  // Member: kun tier ('standard'|'pro') → backend mapper til ollama flash/pro.
  const [provChoice, setProvChoice] = useState<string>(() => {
    try { return localStorage.getItem(PROV_KEY) || 'deepseek' } catch { return 'deepseek' }
  })
  const [selModel, setSelModel] = useState(() => {  // konkret model-id (owner) / tier (member)
    try { return localStorage.getItem(MODEL_KEY) || '' } catch { return '' }
  })
  // Alle visible-klare providers + modeller (owner). Hentes fra /chat/visible-providers.
  const [providers, setProviders] = useState<Array<{ id: string; models: string[] }>>([])
  const [modelOpen, setModelOpen] = useState(false)
  const [modelQuery, setModelQuery] = useState('')
  const [thinkMode, setThinkMode] = useState<ThinkingMode>(() => readThinkingMode())
  const ref = useRef<HTMLTextAreaElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const dictation = useDictation((t) => setText((cur) => (cur ? cur + ' ' : '') + t), config)

  // Owner → hent hele paletten af visible-klare providers (ENGANG pr. forbindelse).
  //
  // To fælder gjorde dette til en storm. `providers.length` var stop-betingelsen,
  // men den er RESULTATET — ikke et bevis på at vi har spurgt. Så længe svaret
  // ikke var landet, var længen 0, og hver render fyrede et nyt kald. Og `config`
  // er et NYT objekt på hver render (se effekten nedenfor), så under en tur —
  // hvor composeren re-rendres per stream-event — blev der fyret et kald per
  // event. Målt 11/11-2026: 3.577 kald på ét minut, 3.986 × 429 mod Bjørns
  // egen IP. Rate-limiteren svarede, men svaret blev kastet væk, og løkken
  // fortsatte. Guarden er derfor et FORSØGT: én hentning pr. (base, token).
  const provForsoegtRef = useRef<string | null>(null)
  const _provBase = config?.apiBaseUrl
  const _provToken = config?.authToken
  useEffect(() => {
    if (!isOwner || !_provBase) return
    const noegle = `${_provBase}|${_provToken ?? ''}`
    if (provForsoegtRef.current === noegle) return
    provForsoegtRef.current = noegle
    let alive = true
    const cfg = { apiBaseUrl: _provBase, authToken: _provToken ?? null }
    import('../../lib/api').then(({ getVisibleProviders }) =>
      getVisibleProviders(cfg).then((p) => { if (alive) setProviders(p) }),
    )
    return () => { alive = false }
  }, [isOwner, _provBase, _provToken])

  // Persistér provider + model så man ikke ryger tilbage til Deepseek-default.
  // (permission persisteres nu i PermissionContext.)
  useEffect(() => {
    try { localStorage.setItem(PROV_KEY, provChoice) } catch { /* ignore */ }
  }, [provChoice])
  useEffect(() => {
    try { localStorage.setItem(MODEL_KEY, selModel) } catch { /* ignore */ }
  }, [selModel])

  // Ægte context-ring: hent det effektive vindue for den VALGTE provider/model,
  // så ringens nævner er modellens reelle loft (deepseek 1M ≠ et 64k-model).
  // Falder tilbage til den globale autocompat-tærskel (compactAt) ved 0/ukendt.
  const [effectiveCtx, setEffectiveCtx] = useState(0)
  // Afhæng af de PRIMITIVE værdier — ikke `config`-objektets identitet. ChatView
  // (m.fl.) genskaber `{apiBaseUrl, authToken}` som et NYT objekt på hver render;
  // under polling (~2×/sek) gav det en uendelig model-context-refetch-loop der
  // sultede stream-SSE'en på single-worker-API'et → "spinner drejer, stopper,
  // intet svar" (Bjørn 2026-06-16). Primitive deps → kun ægte ændringer refetcher.
  const _apiBaseUrl = config?.apiBaseUrl
  const _authToken = config?.authToken
  useEffect(() => {
    if (!_apiBaseUrl) return
    let alive = true
    const cfg = { apiBaseUrl: _apiBaseUrl, authToken: _authToken ?? null }
    import('../../lib/api').then(({ getModelContext }) =>
      getModelContext(cfg, provChoice, selModel)
        .then((r) => { if (alive) setEffectiveCtx(r.effective || 0) })
        .catch(() => { if (alive) setEffectiveCtx(0) }),
    )
    return () => { alive = false }
  }, [_apiBaseUrl, _authToken, provChoice, selModel])
  const ringDenominator = effectiveCtx || compactAt

  useEffect(() => {
    onGauge?.({ tokens: contextTokens, denominator: ringDenominator, provider: provChoice, model: selModel })
    // `onGauge` udelades: kalderen gendanner den paa hver render, og at afhaenge
    // af den ville goere effekten til en loekke.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [contextTokens, ringDenominator, provChoice, selModel])

  // Member: standard/pro. Owner: konkret model afhænger af valgt provider.
  const memberTier: 'standard' | 'pro' = selModel === 'pro' ? 'pro' : 'standard'
  // Pæne provider-labels; ukendte vises bare med deres id.
  const PROVIDER_LABELS: Record<string, string> = {
    deepseek: 'Deepseek', ollama: 'Ollama', 'github-copilot': 'Copilot', groq: 'Groq',
    mistral: 'Mistral', sambanova: 'SambaNova', 'nvidia-nim': 'NVIDIA',
    openrouter: 'OpenRouter', opencode: 'OpenCode', 'openai-codex': 'Codex',
  }
  const provLabel = (id: string) => PROVIDER_LABELS[id] || id
  // Owner-provider-liste: fetchede providers, eller deepseek/ollama indtil de loader.
  const ownerProviders: string[] = providers.length
    ? providers.map((p) => p.id)
    : ['deepseek', 'ollama']
  const _deepseekFallback = [
    'deepseek-v4-flash', 'deepseek-v4-pro',
  ]
  const modelsFor = (pid: string) => providers.find((p) => p.id === pid)?.models
    ?? (pid === 'deepseek' ? _deepseekFallback : [])
  const modelLabel = (pid: string, id: string) => pid === 'deepseek'
    ? id.replace(/^deepseek-/, '').replace(/(^|-)v(\d+)/g, '$1V$2').replace(/-([a-z])/g, (_, c: string) => ` ${c.toUpperCase()}`)
    : id.replace(':cloud', '')
  const currentModelLabel = isOwner
    ? (selModel ? modelLabel(provChoice, selModel) : 'Vælg model')
    : (memberTier === 'pro' ? 'Pro' : 'Standard')
  const selectedProviderModels = modelsFor(provChoice)
  const filteredProviderModels = selectedProviderModels.filter((id) =>
    modelLabel(provChoice, id).toLocaleLowerCase().includes(modelQuery.toLocaleLowerCase()),
  )
  const visibleProviderModels = modelQuery
    ? filteredProviderModels.slice(0, 7)
    : [
        ...filteredProviderModels.filter((id) => id === selModel),
        ...filteredProviderModels.filter((id) => id !== selModel),
      ].slice(0, 7)

  // Auto-resize: composer vokser med teksten (op til CSS max-height, derefter
  // scroller den indvendigt) i stedet for at være en fast 2-rækkers boks.
  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [text])

  // Upload droppede/valgte filer; vis chip straks (object-URL preview), sæt id når
  // uploadet. session_id resolves ÉN gang pr. drop (lazy-opretter ved ny chat).
  const addFiles = async (files: FileList | File[]) => {
    const list = Array.from(files)
    const entries = list.map((file) => {
      const localId = `${file.name}-${file.size}-${performance.now()}-${Math.round(file.lastModified)}`
      const isImage = file.type.startsWith('image/')
      const src = isImage ? URL.createObjectURL(file) : undefined
      setAttachments((a) => [...a, { localId, name: file.name, src, isImage, uploading: true }])
      return { file, localId }
    })
    const fail = (localId: string) =>
      setAttachments((a) => a.map((x) => (x.localId === localId ? { ...x, uploading: false, error: true } : x)))
    if (!config) { entries.forEach((e) => fail(e.localId)); return }
    let sid: string
    try { sid = await getSessionId() } catch { entries.forEach((e) => fail(e.localId)); return }
    for (const { file, localId } of entries) {
      uploadAttachment(config, file, sid)
        .then((r) => setAttachments((a) => a.map((x) => (x.localId === localId ? { ...x, id: r.id, uploading: false } : x))))
        .catch(() => fail(localId))
    }
  }

  const removeAttachment = (localId: string) => setAttachments((a) => a.filter((x) => x.localId !== localId))

  // Electron fanger fil-drops på window-niveau og navigerer væk medmindre vi
  // preventDefault DER. Håndtér selve droppet globalt (ref → altid nyeste addFiles).
  const addFilesRef = useRef(addFiles)
  addFilesRef.current = addFiles
  useEffect(() => {
    const onDragOver = (e: DragEvent) => {
      e.preventDefault()
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'
      setDragOver(true)
    }
    const onDragLeave = (e: DragEvent) => { if (e.relatedTarget === null) setDragOver(false) }
    const onDrop = (e: DragEvent) => {
      e.preventDefault()
      setDragOver(false)
      if (e.dataTransfer?.files?.length) addFilesRef.current(e.dataTransfer.files)
    }
    window.addEventListener('dragover', onDragOver)
    window.addEventListener('dragleave', onDragLeave)
    window.addEventListener('drop', onDrop)
    return () => {
      window.removeEventListener('dragover', onDragOver)
      window.removeEventListener('dragleave', onDragLeave)
      window.removeEventListener('drop', onDrop)
    }
  }, [])

  // Luk popovers ved klik udenfor.
  useEffect(() => {
    if (!menuOpen && !permOpen && !modelOpen) return
    const close = () => { setMenuOpen(false); setPermOpen(false); setModelOpen(false) }
    window.addEventListener('click', close)
    return () => window.removeEventListener('click', close)
  }, [menuOpen, permOpen, modelOpen])

  // Enter sender altid (også under streaming — ChatView lægger den i kø).
  // useCallback så identiteten er stabil mellem stream-tickets (deps ændrer sig
  // kun ved faktisk input/valg) → den memo'd textarea re-renderer ikke unødigt.
  const doSend = useCallback((tekstOverstyring?: string) => {
    // Er en upload stadig i gang, har den intet `id` endnu — og `ready`
    // nedenfor ville filtrere den stille ud. Beskeden holdes derfor tilbage
    // her og sendes af effekten længere nede, så snart uploaden har svar.
    if (attachments.some((a) => a.uploading)) {
      ventPaaUploadRef.current = true
      setVenterPaaUpload(true)
      return
    }
    // Store pastes SKAL have en serverreference, før beskeden kan sendes — og de uploades først
    // nu, ved afsendelse (ikke ved indsættelse). Der er INGEN stille inline-fallback: fejler
    // uploaden, bliver beskeden i Composeren sammen med teksten, og chippen tilbyder «Prøv igen».
    if (pasteItems.length > 0 && pasteSendState !== 'ready') {
      if (pasteSendState === 'needs-upload') {
        void pasteSyncAll().then((r) => {
          if (r.ok || r.busy) return // busy: en anden sync holder den — bliv i ventetilstanden
          ventPaaUploadRef.current = false
          setVenterPaaUpload(false)
          sendBegaeretRef.current = true // sendes selv når forbindelsen er tilbage
          setPasteFejl(PASTE_SEND_BLOCKED)
        })
      }
      ventPaaUploadRef.current = true
      setVenterPaaUpload(true)
      return
    }
    // 18/11-2026: teksten kan komme fra FELTET frem for fra state. Under last
    // kan det sidste input-event vaere processeret i DOM'en uden at React har
    // committet `text` endnu — og saa blev beskeden sendt uden sit sidste tegn.
    // Enter-handleren giver derfor `e.currentTarget.value` med, som er den
    // tekst brugeren faktisk ser. Kald uden argument (fx kø-effekten) bruger
    // fortsat state, som der ER committet naar effekten kører.
    const t = emojify((tekstOverstyring ?? text).trim())  // :) ;) :P → 🙂 😉 😛 (vises som emoji i boblen)
    const ready = attachments.filter((a) => a.id && !a.error)
    // A previous send can be waiting for an upload. Never include a mark
    // added later, or a reference removed while waiting.
    const approvedMark = browserDraft?.mark === markAtSend.current ? markAtSend.current : null
    if (!t && !approvedMark && !planDraft?.items.length && ready.length === 0 && pasteItems.length === 0) return
    if (persistPrivateText) pushComposerHistory(t)
    else if (t) {
      const history = memberHistory.current
      if (history[history.length - 1] !== t) history.push(t)
      if (history.length > COMPOSER_HISTORY_MAX) history.shift()
    }
    setHistIdx(-1)
    // Rolle-bevidst routing: owner sender provider + konkret model; member sender
    // kun tier (backend tvinger ollama + flash/pro). Tom = backend-default.
    const sendModel = isOwner ? selModel : memberTier
    const sendProvider = isOwner ? provChoice : ''
    const readyAttachments = ready.map((a) => ({ id: a.id as string, src: a.src, name: a.name, isImage: a.isImage }))

    // Kun mentions der STADIG står i teksten — sletter brugeren «@fil», skal
    // referencen ikke med. Ordgrænse-tjek så @a.py ikke matcher @a.pyc.
    const mentions: FilMention[] = [...mentionsRef.current.entries()]
      .filter(([rel]) => new RegExp(`(^|\\s)@${rel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?=\\s|$)`).test(t))
      .map(([rel, path]) => ({ rel, path }))

    const emit = (finalText: string) => {
      mentionsRef.current = new Map()
      // RÆKKEFØLGEN ER BÆRENDE (målt 28/10-2026): kladden skal tømmes FØR
      // `onSend`, ikke efter. `onSend` kan skifte samtale, og så unmountes
      // denne Composer i samme cyklus — og `usePersistedState`s unmount-effekt
      // skriver `nyeste.current` til localStorage. Stod `setText('')` bagefter,
      // ville den skrive den GAMLE tekst tilbage som kladde, og besked 2 ville
      // starte med besked 1 i feltet. Repro-testen fangede præcis det:
      // `expected '"besked 1"' to be '""'`.
      rydText()
      setAttachments([])
      sendBegaeretRef.current = false
      setPasteFejl(null)
      // Pastes er nu afsendt: ud af kladden, men bevaret lokalt som cache (kan vises uden netværk).
      void pasteMarkSent()
      const lines = planDraft?.items.map(r => 'Filreference · ' + lineLabel(r)).join('\n')
      if (lines) planDraft?.clear()
      const area = approvedMark ? browserMarkText(approvedMark) : null
      markAtSend.current = null
      if (area) browserDraft?.clear()
      onSend([finalText, lines, area].filter(Boolean).join('\n\n'), {
        ...takeTiming(),
        planMode,
        permission,
        attachments: readyAttachments,
        mentions,
        projectId: projektId,
        model: sendModel,
        providerChoice: sendProvider,
        thinkingMode: thinkMode,
      })
    }

    if (pasteItems.length === 0) {
      // Ingen eksternaliserede pastes: send som før.
      emit(t)
      return
    }

    // Alle pastes har en serverreference (se vagten ovenfor): føj dem til beskeden i den
    // rækkefølge de blev indsat. Serverreferencen er den kanoniske, persisterede beskedværdi;
    // modellen ser den fulde tekst præcis én gang (`project_paste_for_model` på serveren).
    const suffix = pasteReferences.join('\n')
    emit(t ? `${t}\n\n${suffix}` : suffix)
  }, [browserDraft, planDraft, text, attachments, pasteItems, pasteSendState, pasteReferences, pasteSyncAll, pasteMarkSent, config, isOwner, persistPrivateText, selModel, memberTier, provChoice, planMode, permission, thinkMode, projektId, onSend, takeTiming])
  doSendRef.current = doSend

  // Anden halvdel af vent-og-send: når den sidste upload har fået svar (eller
  // fejlet), sendes den besked der blev holdt tilbage. `doSend` lukker over de
  // NUVÆRENDE vedhæftninger, fordi den er genskabt i denne render — derfor er
  // den med i afhængighederne og ikke kaldt gennem en ref.
  useEffect(() => {
    if (!ventPaaUploadRef.current) return
    if (attachments.some((a) => a.uploading)) return
    // Pastes: vent mens de uploades. Fejler uploaden, har syncAll-svaret allerede ophævet
    // ventetilstanden (så knappen ikke spinner for evigt).
    if (pasteItems.length > 0 && pasteSendState !== 'ready') return
    ventPaaUploadRef.current = false
    setVenterPaaUpload(false)
    doSend()
  }, [attachments, doSend, pasteItems.length, pasteSendState])

  // Forbindelsen er tilbage, og brugeren HAR trykket send, mens uploaden fejlede: prøv igen
  // og send — én gang. Ellers sendes der aldrig noget af sig selv (ingen overraskelser).
  useEffect(() => {
    const online = () => {
      if (!sendBegaeretRef.current) return
      sendBegaeretRef.current = false
      setPasteFejl(null)
      void pasteRetry().then((r) => { if (r.ok) doSendRef.current() })
    }
    window.addEventListener('online', online)
    return () => window.removeEventListener('online', online)
  }, [pasteRetry])

  /** Sættes af forslags-blokken nedenfor; kaldes fra `send`. */
  const meldEget = useRef<() => void>(() => { /* intet forslag endnu */ })
  const send = useCallback((tekstOverstyring?: string, at = performance.now()) => {
    // Sender han sin EGEN besked mens et forslag stod der, er forslaget
    // vraget. Kun ét bit: at det ikke blev brugt. Hans tekst følger aldrig
    // med (se `meldValg`). Gennem en ref, fordi `meld` hører til
    // forslags-blokken længere nede — og den hører hjemme dér, sammen med
    // resten af forslaget.
    meldEget.current()
    // `/side <opgave>` er en KOMMANDO, ikke en besked. Den åbner opret-boksen
    // med teksten forudfyldt og sendes ALDRIG til modellen.
    const somKommando = (tekstOverstyring ?? text).trim()
    if (/^\/side(\s|$)/i.test(somKommando)) {
      setSideDialog(somKommando.replace(/^\/side\s*/i, ''))
      rydText()
      return
    }
    markAtSend.current = browserDraft?.mark ?? null
    if ((somKommando || attachments.length || pasteItems.length) && !/^\/compact(\s|$)/i.test(somKommando)) beginTiming(at)
    doSend(tekstOverstyring)
  }, [browserDraft, doSend, text, setText, attachments.length, pasteItems.length, beginTiming])

  // @fil-komplettering. Kun for ejeren: endpointet læser værtens disk.
  const filnavne = useFileMention(config, isOwner)

  // Auto-forslag (17/9-2026, Bjørn): et bud på den NÆSTE besked, bygget på
  // samtalen — ikke på det han er i gang med at skrive. Det stod først som
  // ghost-tekst efter markøren, og dommen var klar samme dag: «det kommer
  // dumpende mens jeg skriver, det er virkelig træls». Et forslag der
  // konkurrerer med hans egne ord er en afbrydelse.
  //
  // Så det bor dér hvor pladsholderen står — i det TOMME felt. Tab tager imod
  // (grå bliver til rigtig tekst), Enter sender. Skriver han selv, er
  // forslaget væk af sig selv, fordi feltet ikke længere er tomt.
  //
  // IKKE mens et svar streamer: forslaget kører på samme GPU som det synlige
  // svar, og husets egen erfaring er at det køer bagved (recall-embeds ventede
  // 28–91 s). Og der er intet at foreslå før svaret er der.
  const tomtFelt = text === ''
  const forslag = useForslag(config, sessionId, tomtFelt && !compacting && !streaming, streaming)
  const smalVisning = useSmalVisning()
  // Escape afviser forslaget — men kun DET forslag. Kommer der et nyt efter
  // næste svar, er det velkomment.
  const [afvistFor, setAfvistFor] = useState('')
  const ghostAktiv = forslag.tekst !== '' && tomtFelt && !filnavne.åben && afvistFor !== forslag.tekst

  // Valget (fase 2, 20/9-2026). Bjørn: «vi skal gemme brugerens valg, dvs. om
  // de brugte den suggested (tab) i composer eller skrev der egen besked».
  //
  // ÉT terminalt valg pr. forslag: tager han det med Tab og retter i det, er
  // svaret stadig at han tog det. Vagten står her OG i basen — klienten kan
  // sende dobbelt (en genrender), og basen kan få et valg fra en klient der
  // ikke husker at den allerede har meldt.
  const meldt = useRef<{ vist: string; valgt: string }>({ vist: '', valgt: '' })
  // Det SIDST viste forslag, gemt hver for sig. `useForslag` rydder sit
  // forslag i samme øjeblik han taster — feltet er jo ikke længere tomt — og
  // uden den her ville «eget» aldrig kunne meldes: på afsendelses-tidspunktet
  // er der intet forslag tilbage at pege på.
  const sidstVist = useRef<{ forslag: Forslag; sid: string } | null>(null)
  const meld = useCallback((valg: Valg, hvad?: { forslag: Forslag; sid: string }) => {
    const f = hvad?.forslag ?? forslag
    const sid = hvad?.sid ?? sessionId
    if (!config || !sid || !f.id) return
    if (valg === 'vist') {
      if (meldt.current.vist === f.id) return
      meldt.current.vist = f.id
      sidstVist.current = { forslag: f, sid }
    } else {
      if (meldt.current.valgt === f.id) return
      meldt.current.valgt = f.id
    }
    meldValg(config, f, valg, sid)
  }, [config, sessionId, forslag])
  meldEget.current = () => {
    const vist = sidstVist.current
    if (vist && meldt.current.valgt !== vist.forslag.id) meld('eget', vist)
  }

  // «Vist» er dét der opfylder kravet om at et forslag der ALDRIG kom på
  // skærmen ikke tælles med: blev det hentet og kasseret — feltet var ikke
  // tomt, @-listen var åben, sessionen skiftede — når vi aldrig hertil.
  useEffect(() => {
    if (ghostAktiv) meld('vist')
  }, [ghostAktiv, meld])

  // Stabile handlers til den memo'd textarea (ellers re-renderer den hvert tick).
  // Bruger-input nulstiller historik-navigationen (man redigerer draften igen).
  const onInputChange = useCallback((e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const v = e.target.value
    // Smal visning (PWA på telefon) har ingen Tab: mellemrum i det tomme felt tager
    // imod forslaget. Det sker her og ikke i keydown, fordi softkeyboards ofte sender
    // key «Unidentified» for mellemrum — input-eventet er det der altid kommer.
    if (smalVisning && ghostAktiv && erAcceptMellemrum(text, v)) {
      const ta = e.target
      meld('accepteret')
      setText(forslag.tekst); setHistIdx(-1)
      requestAnimationFrame(() => {
        try { ta.selectionStart = ta.selectionEnd = forslag.tekst.length } catch { /* noop */ }
      })
      return
    }
    setText(v); setHistIdx(-1)
    filnavne.opdater(v, e.target.selectionStart ?? v.length)
  }, [filnavne, smalVisning, ghostAktiv, text, meld, setText, forslag.tekst])

  const onInputKeyDown = useCallback((e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    // Mention-listen skal have tasterne FØR historik og send — ellers
    // sender Enter beskeden mens man står og vælger en fil.
    if (filnavne.åben) {
      if (e.key === 'Escape') { e.preventDefault(); filnavne.luk(); return }
      if (e.key === 'ArrowDown') { e.preventDefault(); filnavne.flyt(1); return }
      if (e.key === 'ArrowUp') { e.preventDefault(); filnavne.flyt(-1); return }
      if (e.key === 'Tab' || (e.key === 'Enter' && !e.shiftKey)) {
        e.preventDefault()
        const r = filnavne.vælg(e.currentTarget.value)
        if (r) {
          const ta = e.currentTarget
          mentionsRef.current.set(r.fil.rel, r.fil.path)
          setText(r.tekst)
          requestAnimationFrame(() => {
            try { ta.selectionStart = ta.selectionEnd = r.caret } catch { /* noop */ }
          })
        }
        return
      }
    }
    // Auto-forslag: Tab tager imod, Escape afviser (17/9-2026, Bjørn). Kun når
    // der FAKTISK står et forslag — ellers ville Tab ikke længere flytte fokus
    // ud af feltet, og Escape ville gøre ingenting.
    if (ghostAktiv) {
      if (e.key === 'Escape') {
        e.preventDefault(); meld('afvist'); setAfvistFor(forslag.tekst); return
      }
      if (e.key === 'Tab') {
        e.preventDefault()
        // Grå bliver til rigtig tekst i feltet — derefter er det hans egen
        // besked, som kan rettes i eller sendes med Enter.
        const ta = e.currentTarget
        meld('accepteret')
        setText(forslag.tekst)
        requestAnimationFrame(() => {
          try { ta.selectionStart = ta.selectionEnd = forslag.tekst.length } catch { /* noop */ }
        })
        return
      }
    }
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      // Feltets faktiske vaerdi, ikke React-state: under last kan det sidste
      // input-event vaere i DOM'en uden at state er committet, og saa mistede
      // beskeden sit sidste tegn (18/11-2026).
      send(e.currentTarget.value, e.timeStamp)
      return
    }
    const ta = e.currentTarget
    const caretToEnd = (v: string) => requestAnimationFrame(() => {
      try { ta.selectionStart = ta.selectionEnd = v.length } catch { /* noop */ }
    })
    if (e.key === 'ArrowUp') {
      // Kun genkald historik når caret er på FØRSTE linje (ellers normal caret-flyt).
      if (ta.value.slice(0, ta.selectionStart ?? 0).includes('\n')) return
      const h = persistPrivateText ? loadComposerHistory() : memberHistory.current
      if (h.length === 0) return
      e.preventDefault()
      let idx = histIdx
      if (idx === -1) { histDraftRef.current = ta.value; idx = h.length - 1 } else { idx = Math.max(0, idx - 1) }
      const entry = h[idx] ?? ''
      setHistIdx(idx); setText(entry); caretToEnd(entry)
      return
    }
    if (e.key === 'ArrowDown') {
      if (histIdx === -1) return  // redigerer draft → normal caret-flyt
      // Kun når caret er på SIDSTE linje.
      if (ta.value.slice(ta.selectionStart ?? 0).includes('\n')) return
      e.preventDefault()
      const h = persistPrivateText ? loadComposerHistory() : memberHistory.current
      const idx = histIdx + 1
      if (idx >= h.length) {
        setHistIdx(-1); setText(histDraftRef.current); caretToEnd(histDraftRef.current)
      } else {
        const entry = h[idx] ?? ''
        setHistIdx(idx); setText(entry); caretToEnd(entry)
      }
      return
    }
  }, [send, histIdx, filnavne, ghostAktiv, forslag, persistPrivateText])

  // onPaste: store paste (>tærskel) → gem den STRAKS og varigt lokalt og vis en reference-chip
  // i stedet for at spilde tekst-væggen ind i inputtet. Under tærskel → default (inline).
  // Gated bag pasteStoreEnabled() (default ON). Uden lager (ingen identitet) → inline som før.
  const onInputPaste = useCallback((e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    if (!pasteStoreEnabled()) return
    const pasted = e.clipboardData?.getData('text') ?? ''
    if (!shouldExternalizePaste(pasted)) return  // små pastes: inline uændret
    if (!pasteAvailable) return                // intet lager: teksten forbliver inline, aldrig tabt
    e.preventDefault()
    setPasteFejl(null)
    pasteAdd(pasted)
  }, [pasteAvailable, pasteAdd])

  const removePendingPaste = useCallback(
    (localId: string) => { setPasteFejl(null); void pasteRemove(localId) },
    [pasteRemove],
  )

  const stop = (e: React.MouseEvent) => e.stopPropagation()
  const permLabel = PERMISSIONS.find((p) => p.key === permission)?.label ?? 'Spørg'

  return (
    <div className="composer-shell">
    {/* Kontekst-detaljerne («hvad brugte Jarvis i sidste tur») bor nu i
        Miljø-feltet under Kontekst-rækken (19/9-2026), ikke som en løs linje her. */}
    <div className={`composer ${dragOver ? 'drag-over' : ''}`}>
      {dragOver && <div className="composer-drop-overlay">Slip filer og billeder her</div>}
      {visKontekstRing && ringDenominator > 0 && (
        <div className="composer-ring-corner">
          <ContextRing tokens={contextTokens} compactAt={ringDenominator} overheadTokens={overheadTokens} modelLabel={currentModelLabel} onManualCompact={compacting ? undefined : onManualCompact} />
        </div>
      )}
      {browserDraft?.mark && <DraftMark draft={browserDraft} editor={ref} />}
      {planDraft?.items.map(item => (
        <button type="button" className="composer-line-ref" key={lineLabel(item)}
          aria-label={'Fjern filreference ' + lineLabel(item)} title={lineLabel(item)}
          onClick={() => planDraft.remove(item)}>{item.path}:{item.line} ×</button>
      ))}
      {attachments.length > 0 && (
        <div className="composer-attachments">
          {attachments.map((a) => (
            <div key={a.localId} className={`attach-chip ${a.error ? 'error' : ''}`}>
              {a.isImage && a.src
                ? <img src={a.src} alt={a.name} className="attach-thumb" />
                : <FileText size={14} />}
              <span className="attach-name">{a.error ? 'Fejlede' : a.uploading ? 'Uploader…' : a.name}</span>
              <button type="button" className="attach-remove" aria-label="Fjern" onClick={() => removeAttachment(a.localId)}>
                <X size={12} />
              </button>
            </div>
          ))}
        </div>
      )}
      {pasteItems.length > 0 && (
        <div className="composer-attachments" role="group" aria-label="Indsatte tekster">
          {pasteItems.map((p) => (
            <div key={p.localId} className={`attach-chip paste-pending ${p.state === 'failed' ? 'error' : ''}`} data-state={p.state} data-durable={p.durable}>
              {p.state === 'syncing' ? <Loader2 size={14} className="spin" /> : <FileText size={14} />}
              <span className="attach-name">{pasteChipLabel(p)}</span>
              {p.state === 'failed' && (
                <button type="button" className="attach-retry" onClick={() => { setPasteFejl(null); void pasteRetry() }}>
                  Prøv igen
                </button>
              )}
              <button type="button" className="attach-remove" aria-label={`Fjern indsat tekst på ${p.lineCount} linjer`} onClick={() => removePendingPaste(p.localId)}>
                <X size={12} />
              </button>
            </div>
          ))}
          {pasteFejl && <div className="paste-notice" role="alert">{pasteFejl}</div>}
        </div>
      )}
      {filnavne.åben && (
        <div className="mention-liste" role="listbox" aria-label="Filer">
          {filnavne.forslag.map((f, i) => (
            <button
              key={f.rel}
              type="button"
              role="option"
              aria-selected={i === filnavne.valgt}
              className={`mention-rk${i === filnavne.valgt ? ' valgt' : ''}`}
              onMouseDown={(e) => {
                e.preventDefault()  // behold fokus i feltet
                const r = filnavne.vælg(text, i)
                if (r) { mentionsRef.current.set(r.fil.rel, r.fil.path); setText(r.tekst); ref.current?.focus() }
              }}
            >
              <span className="mention-navn">{f.rel.slice(f.rel.lastIndexOf('/') + 1)}</span>
              <span className="mention-sti">{f.rel}</span>
            </button>
          ))}
        </div>
      )}
      {/* Ghost-laget ligger OVEN PÅ textarea'en (absolut positioneret med
          pointer-events: none), så markøren og markeringen stadig er
          textarea'ens. Det står præcis hvor pladsholderen ville stå, og
          pladsholderen slukkes imens — ellers ville de to skrive oven i
          hinanden. */}
      <div className="composer-input-wrap">
        <ComposerTextArea
          inputRef={ref}
          value={text}
          placeholder={
            streaming ? 'Skriv en follow-up (sendes når J.A.R.V.I.S. er færdig)…'
              : ghostAktiv ? '' : 'Bed om hvad som helst'
          }
          onChange={onInputChange}
          onKeyDown={onInputKeyDown}
          onPaste={onInputPaste}
        />
        {ghostAktiv && (
          <div className="composer-ghost" aria-hidden="true">
            <span className="ghost-forslag">{forslag.tekst}</span>
            <span className="ghost-tast">{smalVisning ? 'Mellemrum' : 'Tab'}</span>
          </div>
        )}
      </div>
      <div className="composer-bar">
        <div className="composer-left">
          {/* + knap med opad-menu */}
          <div className="composer-popover-anchor" onClick={stop}>
            <button
              type="button"
              className="composer-icon-btn"
              aria-label="Tilføj"
              onClick={() => { setMenuOpen((o) => !o); setPermOpen(false) }}
            >
              <Plus size={16} />
            </button>
            {menuOpen && (
              <div className="composer-menu">
                <button type="button" onClick={() => { fileRef.current?.click(); setMenuOpen(false) }}>
                  <Paperclip size={14} /> Tilføj billeder og filer
                </button>
                {timing.available && (
                  <button type="button" className="menu-toggle-row" aria-pressed={timing.armed}
                    onClick={timing.toggle} disabled={timing.checking}>
                    {timing.label}
                    <span className={`toggle ${timing.armed ? 'on' : ''}`}><span className="knob" /></span>
                  </button>
                )}
                {showPlanMode && (
                  <button type="button" className="menu-toggle-row" onClick={() => setPlanMode((p) => !p)}>
                    <ListChecks size={14} /> Planlægningstilstand
                    <span className={`toggle ${planMode ? 'on' : ''}`}><span className="knob" /></span>
                  </button>
                )}
                <button type="button" onClick={() => setMenuOpen(false)}>
                  <Puzzle size={14} /> Plugins <ChevronRight size={14} className="menu-chevron" />
                </button>
              </div>
            )}
          </div>

          {/* permissions dropdown — kun i cowork/code, ikke ren chat */}
          {showPermissions && (
          <div className="composer-popover-anchor" onClick={stop}>
            <button
              type="button"
              className={`composer-perm ${permission === 'trust' ? 'trust' : 'ask'}`}
              onClick={() => { setPermOpen((o) => !o); setMenuOpen(false) }}
            >
              <ShieldCheck size={13} /> {permLabel} <ChevronDown size={12} />
            </button>
            {permOpen && (
              <div className="composer-menu perm-menu">
                {PERMISSIONS.map((p) => (
                  <button
                    key={p.key}
                    type="button"
                    className={`perm-valg ${permission === p.key ? 'active' : ''}`}
                    onClick={() => { setPermission(p.key); setPermOpen(false) }}
                  >
                    <span className="perm-navn">{p.label}</span>
                    <span className="perm-hvad">{p.hvad}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
          )}

          <input
            ref={fileRef}
            type="file"
            multiple
            accept="image/*,.txt,.md,.pdf,.json,.py,.ts,.tsx"
            style={{ display: 'none' }}
            onChange={(e) => { if (e.target.files?.length) addFiles(e.target.files); e.target.value = '' }}
          />
        </div>

        <div className="composer-right">
          {/* Én vælger for udbyder, model og tænkning. Owner ser alle tilgængelige
              udbydere; member ser fortsat kun Standard/Pro. */}
          <div className="composer-popover-anchor" onClick={stop}>
            <button type="button" className="model-pill combined-model-pill"
              aria-label="Model og tænkning" aria-expanded={modelOpen} aria-haspopup="dialog"
              title={`${isOwner ? `${provLabel(provChoice)} · ` : ''}${currentModelLabel} · ${THINK_NAVN[thinkMode]}`}
              onClick={() => { setModelOpen((o) => !o); setModelQuery(''); setPermOpen(false); setMenuOpen(false) }}>
              <span className="combined-model-name">{currentModelLabel}</span>
              <span className="combined-thinking-name">{THINK_KORT[thinkMode]}</span>
              <ChevronDown size={12} aria-hidden="true" />
            </button>
            {modelOpen && (
              <div className="composer-menu combined-model-menu" role="dialog" aria-label="Model og tænkning">
                <div className="combined-menu-heading">Model</div>
                {isOwner ? (
                  <>
                    <label className="combined-provider-field" htmlFor="composer-provider-select">Udbyder</label>
                    <select id="composer-provider-select" className="combined-provider-select"
                      value={provChoice}
                      onChange={(e) => {
                        setProvChoice(e.target.value)
                        setSelModel('')
                        setModelQuery('')
                      }}>
                      {ownerProviders.map((pid) => <option key={pid} value={pid}>{provLabel(pid)}</option>)}
                    </select>
                    {selectedProviderModels.length > 7 && (
                      <input className="combined-model-search" type="search" aria-label="Find model"
                        placeholder={`Find model blandt ${selectedProviderModels.length}…`}
                        value={modelQuery} onChange={(e) => setModelQuery(e.target.value)} />
                    )}
                    <div role="listbox" aria-label="Modeller">
                      {visibleProviderModels.map((id) => (
                        <button key={id} type="button" role="option"
                          aria-selected={selModel === id}
                          className={selModel === id ? 'active' : ''}
                          onClick={() => { setSelModel(id); setModelQuery('') }}>
                          {modelLabel(provChoice, id)}
                          {selModel === id && <span className="combined-check">✓</span>}
                        </button>
                      ))}
                    </div>
                    {selectedProviderModels.length === 0 && <span className="combined-model-loading">Henter modeller…</span>}
                    {selectedProviderModels.length > 0 && visibleProviderModels.length === 0 && <span className="combined-model-loading">Ingen modeller matcher søgningen.</span>}
                  </>
                ) : (
                  <div role="listbox" aria-label="Modeller">
                    {(['standard', 'pro'] as const).map((tier) => (
                      <button key={tier} type="button" role="option"
                        aria-selected={memberTier === tier} className={memberTier === tier ? 'active' : ''}
                        onClick={() => setSelModel(tier)}>
                        {tier === 'pro' ? 'Pro' : 'Standard'}
                        {memberTier === tier && <span className="combined-check">✓</span>}
                      </button>
                    ))}
                  </div>
                )}
                <div className="combined-menu-divider" />
                <label className="combined-menu-heading" htmlFor="composer-thinking-slider">Tænkning</label>
                <input id="composer-thinking-slider" className="combined-thinking-slider" type="range"
                  min="0" max="2" step="1"
                  aria-label="Tænkning" aria-valuetext={THINK_NAVN[thinkMode]}
                  value={(['fast', 'think', 'deep'] as const).indexOf(thinkMode)}
                  onChange={(e) => {
                    const mode = (['fast', 'think', 'deep'] as const)[Number(e.target.value)]
                    if (!mode) return
                    setThinkMode(mode)
                    writeThinkingMode(mode)
                  }}
                />
                <div className="combined-thinking-labels" aria-hidden="true">
                  <span>Hurtig</span><span>Automatisk</span><span>Dyb</span>
                </div>
                <div className="combined-thinking-help">{THINK_HJAELP[thinkMode]}</div>
              </div>
            )}
          </div>
          {dictation.supported && (
            <button
              type="button"
              className={`composer-icon-btn ${dictation.listening ? 'listening' : ''} ${dictation.transcribing ? 'transcribing' : ''}`}
              aria-label={dictation.transcribing ? 'Transskriberer…' : dictation.listening ? 'Stop optagelse' : 'Dikter'}
              title={dictation.transcribing ? 'Transskriberer…' : dictation.listening ? 'Stop optagelse' : 'Dikter'}
              disabled={dictation.transcribing}
              onClick={() => (dictation.listening ? dictation.stop() : void dictation.start())}
            >
              <Mic size={16} />
            </button>
          )}
          {streaming ? (
            <button
              type="button"
              className="composer-send composer-stop"
              disabled={!onStop}
              onClick={onStop}
              aria-label="Stop"
              title={onStop ? "Stop J.A.R.V.I.S." : "Afventer bekræftelse af aktiv tur"}
            >
              <Square size={12} strokeWidth={2.5} />
            </button>
          ) : tomt && voiceSupported && onVoice ? (
            /* Tomt felt → Puls-mærket, som i mobilappen: «I hvile er hoejre knap
               en voice-knap; saa snart der er tekst, bliver den send». Foer laa
               samtale-mode bag en 🎙️-emoji oppe i panel-raekken, hvor den var
               svaer at faa oeje paa og ikke lignede mobilens.
               Bjørn 21/9-2026: «Vi skal have samme i desk» — derfor husets
               delte mærke (JarvisRing) og ikke lucides AudioWaveform. Mærket er
               samtale-ikonet; pilen og firkanten er handlinger. */
            <button
              type="button"
              className="composer-send composer-voice"
              onClick={onVoice}
              aria-label="Start samtale"
              title="Start samtale med stemmen"
            >
              <JarvisRing size={15} />
            </button>
          ) : venterPaaUpload ? (
            /* Uploaden er ikke færdig endnu — beskeden venter og sendes selv,
               så «der sker noget» er synligt i stedet for tavst. */
            <button
              type="button"
              className="composer-send composer-waiting"
              onClick={(e) => send(undefined, e.timeStamp)}
              aria-label="Venter på upload — sender automatisk"
              title="Uploaden er ikke færdig — beskeden sendes automatisk om et øjeblik"
            >
              <Loader2 size={14} strokeWidth={2.5} className="spin" />
            </button>
          ) : (
            <button
              type="button"
              className="composer-send"
              disabled={tomt}
              onClick={(e) => send(undefined, e.timeStamp)}
              aria-label="Send"
            >
              <ArrowUp size={14} strokeWidth={2.5} />
            </button>
          )}
        </div>
      </div>
    </div>
    <p className="composer-disclaimer">
      J.A.R.V.I.S. kan tage fejl — dobbelttjek vigtige svar.
      {onOpenPrivacy && (
        <> · <button type="button" className="composer-privacy-link" onClick={onOpenPrivacy}>Privatliv &amp; cookies</button></>
      )}
    </p>
    {visProjekter && config && (
      <ProjektVaelger config={config} sessionId={sessionId} getSessionId={getSessionId} onChange={setProjektId} />
    )}
    {footerSlot && <div className="composer-footer-slot">{footerSlot}</div>}
    {sideDialog !== null && (
      <SideOpgaveDialog
        config={config}
        startTekst={sideDialog}
        onClose={() => setSideDialog(null)}
      />
    )}
    </div>
  )
}
