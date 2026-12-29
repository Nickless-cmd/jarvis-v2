import { useState, useCallback, useEffect, useRef, useMemo, type ReactNode } from 'react'
import { AppState, Keyboard, Text, TextInput, View } from 'react-native'
import * as Crypto from 'expo-crypto'
import * as Store from 'expo-secure-store'
import {
  Check,
  Camera,
  FileText,
  Headphones,
  MapPin,
  Image,
  Search,
  Settings,
  Folder,
  Plus,
  SlidersHorizontal,
  Shield,
  Sparkles,
  Briefcase,
  House,
  Ellipsis,
  MessageCircle,
  KeyRound,
  Sun,
  ArrowUpRight,
  MessagesSquare,
} from 'lucide-react-native'
import { useTheme } from '../theme/ThemeContext'
import { greetingFor } from '../lib/greeting'
import type { ApiConfig, ChatMessage } from '../lib/types'
import { ContextRing } from '../components/ContextRing'
import type { ContextUsage, Notifikation } from '../lib/apiClient'
import type { Tilladelse } from '../lib/onboarding'
import { alleredeGivneTilladelser } from '../lib/permissionRequests'
import { CompanionStage, ActionRow, Header, mint } from './CompanionStage'
import { Sheet, Choice, Access, ui } from './Sheet'
import { degrees, latestWeather, weatherIntro } from './weather'
import { ConversationContext, Hours, Suggestions } from './Conversation'
import { latestNews, News } from './News'
import { followUps, previousChoices } from './followUps'

export type Navigation = { active: boolean; work: () => void; more: () => void; push: () => void }
type Panel =
  | 'options'
  | 'attachments'
  | 'profile'
  | 'first'
  | 'call'
  | 'plus'
  | 'news'
  | 'weather'
  | 'access'
  | 'start'
  | Tilladelse
  | null
type Action =
  | 'menu'
  | 'settings'
  | 'search'
  | 'conversation'
  | 'model'
  | 'permissions'
  | 'workspace'
  | 'gallery'
  | 'files'
  | 'extras'
  | 'call'
  | 'activity'
  | Tilladelse

export function useCompanion(config: ApiConfig | null, enabled: boolean) {
  const [home, setHome] = useState(true)
  const [panel, show] = useState<Panel>(null)
  const [newsId, setNewsId] = useState<string>()
  const [stepsFor, setStepsFor] = useState<string>()
  const [recent, setRecent] = useState(false)
  const [launch, replay] = useState(0)
  const [refusals, rememberRefusals] = useState<Tilladelse[]>([])
  useEffect(() => {
    rememberRefusals([])
    setNewsId(undefined)
    setStepsFor(undefined)
  }, [config?.apiBaseUrl, config?.localUserId])
  const [city, setCity] = useState('')
  const [storage, setStorage] = useState('')
  const [failed, setFailed] = useState(false)
  const interacted = useRef(false)
  const begin = useCallback(() => {
    interacted.current = true
    setHome(false)
  }, [])
  const back = useCallback(() => {
    interacted.current = true
    Keyboard.dismiss()
    setHome(true)
  }, [])
  useEffect(() => {
    if (!enabled || !config?.localUserId) return
    let live = true
    void (async () => {
      const digest = await Crypto.digestStringAsync(
        Crypto.CryptoDigestAlgorithm.SHA256,
        JSON.stringify([config.apiBaseUrl, config.localUserId]),
      )
      const key = 'companion.' + digest
      const value = await Store.getItemAsync(key)
      if (!live) return
      const pref = value ? JSON.parse(value) : {}
      setStorage(key)
      setCity(typeof pref.city === 'string' ? pref.city : '')
      setRecent(pref.recent === true)
      if (!interacted.current && pref.recent === true) setHome(false)
    })().catch(() => {
      if (live) setFailed(true)
    })
    return () => {
      live = false
    }
  }, [enabled, config?.apiBaseUrl, config?.localUserId])
  const write = useRef(Promise.resolve())
  const save = (useRecent: boolean, location: string) => {
    setRecent(useRecent)
    setCity(location)
    if (!storage) {
      setFailed(true)
      return
    }
    write.current = write.current
      .then(() => Store.setItemAsync(storage, JSON.stringify({ recent: useRecent, city: location })))
      .then(() => setFailed(false))
      .catch(() => setFailed(true))
  }
  const access = async (kind: Tilladelse, action: () => void) => {
    const allowed = await alleredeGivneTilladelser().catch(() => [] as Tilladelse[])
    if (!allowed.includes(kind)) {
      show(kind)
      return
    }
    begin()
    action()
  }
  return {
    home,
    begin,
    back,
    show,
    panel,
    recent,
    launch,
    animateLaunch: () => replay((n) => n + 1),
    city,
    save,
    failed,
    access,
    refusals,
    rememberRefusals,
    newsId,
    setNewsId,
    stepsFor,
    setStepsFor,
  }
}

interface Props {
  context?: ContextUsage | null
  nav?: Navigation
  state: ReturnType<typeof useCompanion>
  name: string
  code: boolean
  busy: boolean
  pending?: boolean
  bottom: number
  messages: ChatMessage[]
  subject?: string
  posts: Notifikation[] | null
  error: boolean
  action: (a: Action) => void
  mode?: (code: boolean) => void
  draft: (value: string) => void
  children: ReactNode
}

function Weather({ p }: { p: Props }) {
  const { city, recent, save, show, begin } = p.state
  const forecast = latestWeather(p.messages, Date.now())
  const [value, set] = useState(city || forecast?.city || '')
  const ask = () => {
    if (!value.trim()) return
    save(recent, value.trim())
    show(null)
    begin()
    p.draft('Vis mig vejret i ' + value.trim() + ' nu og time for time de næste 12 timer.')
  }
  return (
    <Sheet title="Vejret" close={() => show(null)}>
      {forecast && (
        <>
          <Text style={ui.body}>
            {forecast.city} · {degrees(forecast.now)} · {forecast.description}
          </Text>
          <Hours weather={forecast} />
          {forecast.simple && !p.code && !p.state.home && (
            <Choice
              secondary
              title={p.state.stepsFor === forecast.messageId ? 'Skjul arbejdslinjen' : 'Vis arbejdslinjen'}
              action={() => {
                p.state.setStepsFor(p.state.stepsFor === forecast.messageId ? undefined : forecast.messageId)
                show(null)
              }}
            />
          )}
        </>
      )}
      <Text style={ui.body}>
        Skriv en by uden at dele din placering. Du kan rette spørgsmålet, før du sender det.
      </Text>
      <TextInput
        accessibilityLabel="By"
        placeholder="By"
        placeholderTextColor="#97abab"
        value={value}
        onChangeText={set}
        maxLength={100}
        style={{ fontSize: 16, color: 'white', padding: 14, backgroundColor: '#253030', borderRadius: 18 }}
      />
      <Choice title="Skriv i samtalen" action={ask} disabled={!value.trim()} />
      {!!city && (
        <Choice
          secondary
          title="Glem gemt by"
          action={() => {
            save(recent, '')
            set('')
          }}
        />
      )}
    </Sheet>
  )
}

export function profileIntro(city: string | undefined, hour: number) {
  if (!city) return 'Et overblik, før du skriver'
  const part = hour < 5 ? 'nat' : hour < 10 ? 'morgen' : hour < 18 ? 'dag' : 'aften'
  return 'Din ' + part + ' i ' + city
}

function Tools({ p, weatherCity }: { p: Props; weatherCity?: string }) {
  const { show, panel, access, recent, save, city, failed, begin } = p.state
  const close = () => show(null)
  const openChat = () => {
    close()
    begin()
    if (p.code && !p.busy) p.mode?.(false)
  }
  if (!panel || !p.nav) return null
  const accessProps = {
    onPush: p.nav?.push,
    refusals: p.state.refusals,
    rememberRefusals: p.state.rememberRefusals,
    city: city || weatherCity,
    manualWeather: () => show('weather'),
    use: (k: Tilladelse) => run(k === 'mikrofon' && panel === 'call' ? 'call' : k)(),
  }
  const run = (a: Action) => () => {
    close()
    begin()
    p.action(a)
  }
  const use = (k: Tilladelse) => () => {
    close()
    void access(k, run(k))
  }
  switch (panel) {
    case 'news':
      return (
        <News
          post={p.error ? null : latestNews(p.posts?.filter((x) => x.id === p.state.newsId) ?? null)}
          close={close}
          all={() => {
            close()
            p.action('activity')
          }}
        />
      )
    case 'weather':
      return <Weather p={p} />
    case 'first':
      return <Access first close={close} {...accessProps} />
    case 'start':
      return (
        <Sheet title="Hvordan skal jeg åbne?" close={close} back={() => show('profile')}>
          <Text style={ui.body}>
            Valget gælder ved en ny start. Når du vender tilbage, fortsætter du hvor du var.
          </Text>
          <ActionRow
            icon={recent ? House : Check}
            title="Levende start"
            detail="Et overblik, før du skriver"
            action={() => {
              p.state.animateLaunch()
              save(false, city)
              close()
              p.state.back()
            }}
          />
          <ActionRow
            divider
            icon={recent ? Check : MessageCircle}
            title="Direkte i chatten"
            detail="Fortsæt, hvor du slap"
            action={() => {
              p.state.animateLaunch()
              save(true, city)
              openChat()
            }}
          />
          <Choice
            title="Åbn som valgt"
            action={() => {
              close()
              p.state.animateLaunch()
              if (recent) openChat()
              else p.state.back()
            }}
          />
          {failed && (
            <Text accessibilityRole="alert" style={ui.body}>
              Kunne ikke gemme valget på telefonen.
            </Text>
          )}
        </Sheet>
      )
    case 'plus':
      return (
        <Sheet
          title="Tilføj til chatten"
          close={close}
          shortcut={{ label: 'Billeder, filer og mere', press: () => show('attachments') }}
        >
          <ActionRow icon={Camera} title="Kamera" detail="Vis mig noget" action={use('kamera')} />
          <ActionRow
            divider
            icon={MapPin}
            title="Placering"
            detail="Brug dit område til vejret"
            action={use('lokation')}
          />
          <ActionRow
            divider
            icon={KeyRound}
            title="Administrér adgange"
            detail="Jeg guider dig"
            action={() => show('access')}
          />
        </Sheet>
      )
    case 'attachments':
      return (
        <Sheet title="Billeder, filer og mere" close={close} back={() => show('plus')}>
          <ActionRow icon={Image} title="Vælg billede" detail="" action={run('gallery')} />
          <ActionRow divider icon={FileText} title="Vedhæft fil" detail="" action={run('files')} />
          <ActionRow
            divider
            icon={Headphones}
            title="Tal med Jarvis"
            detail="Start en samtale"
            action={() => {
              close()
              void alleredeGivneTilladelser()
                .then((granted) => {
                  if (granted.includes('mikrofon')) run('call')()
                  else show('call')
                })
                .catch(() => show('call'))
            }}
          />
          <ActionRow icon={Plus} title="Flere muligheder" detail="" action={run('extras')} />
        </Sheet>
      )
    case 'profile':
      return (
        <Sheet
          shortcut={{ label: 'Samtaler og indstillinger', press: () => show('options') }}
          title={p.name && p.name !== 'Jarvis' ? 'Hej, ' + p.name.split(' ')[0] : 'Profil'}
          close={close}
        >
          <ActionRow
            icon={House}
            title="Levende start"
            detail={profileIntro(city || weatherCity, new Date().getHours())}
            action={() => {
              close()
              p.state.back()
            }}
          />
          <ActionRow
            divider
            icon={MessageCircle}
            title="Seneste chat"
            detail={p.code ? 'Åbn din seneste chat' : p.subject || 'Fortsæt, hvor du slap'}
            action={openChat}
          />
          <ActionRow
            divider
            icon={Sun}
            title="Sammenlign start"
            detail="Vælg, hvor Jarvis åbner"
            action={() => show('start')}
          />
          <ActionRow
            divider
            icon={KeyRound}
            title="Adgange"
            detail="Se og ændr dine valg"
            action={() => show('access')}
          />
          <ActionRow
            divider
            icon={ArrowUpRight}
            title="Prøv første opstart"
            detail="Gennemgå adgange i dit tempo"
            action={() => show('first')}
          />
        </Sheet>
      )
    case 'options':
      return (
        <Sheet title="Samtaler og indstillinger" close={close} back={() => show('profile')}>
          <ActionRow icon={MessagesSquare} title="Samtaler" detail="" action={run('menu')} />
          <ActionRow divider icon={Search} title="Søg i samtalen" detail="" action={run('search')} />
          <ActionRow
            divider
            icon={Briefcase}
            title="Arbejde"
            detail=""
            action={() => {
              close()
              p.nav?.work()
            }}
          />
          <ActionRow icon={Sparkles} title="Model" detail="" action={run('model')} />
          {p.code && (
            <>
              <ContextRing brug={p.context ?? null} />
              <ActionRow icon={Folder} title="Arbejdsområde" detail="" action={run('workspace')} />
              <ActionRow icon={Shield} title="Godkendelser" detail="" action={run('permissions')} />
            </>
          )}
          <ActionRow
            divider
            icon={SlidersHorizontal}
            title="Samtaleindstillinger"
            detail=""
            action={run('conversation')}
          />
          <ActionRow icon={Settings} title="Indstillinger" detail="" action={run('settings')} />
          <ActionRow
            divider
            icon={Ellipsis}
            title="Mere"
            detail=""
            action={() => {
              close()
              p.nav?.more()
            }}
          />
        </Sheet>
      )
    default:
      return (
        <Access
          initial={panel === 'access' ? undefined : panel === 'call' ? 'mikrofon' : panel}
          close={close}
          {...accessProps}
        />
      )
  }
}

export function CompanionFrame(p: Props) {
  const { home, begin, back, show } = p.state
  const theme = useTheme()
  const [now, tick] = useState(Date.now)
  useEffect(() => {
    if (!p.nav?.active) return
    const refresh = () => tick(Date.now())
    refresh()
    const timer = setInterval(refresh, 60000)
    const sub = AppState.addEventListener('change', (s) => {
      if (s === 'active') refresh()
    })
    return () => {
      clearInterval(timer)
      sub.remove()
    }
  }, [home, p.nav?.active])
  // The latest message may be newer than the last one-minute clock tick.
  const forecast = useMemo(
    () => (p.nav ? latestWeather(p.messages, Date.now()) : null),
    [!!p.nav, p.messages, now],
  )
  const draftRef = useRef(p.draft)
  draftRef.current = p.draft
  const modeRef = useRef(p.mode)
  modeRef.current = p.mode
  const last = p.messages[p.messages.length - 1]
  const reply = useMemo(
    () => ({
      weather: forecast,
      weatherId: forecast?.messageId,
      weatherCardOnly:
        forecast?.simple && !p.code && p.state.stepsFor !== forecast.messageId
          ? forecast.messageId
          : undefined,
      answerId: last?.role === 'assistant' ? String(last.id) : undefined,
      actions: followUps(p.messages, p.code),
      previous: p.code ? undefined : previousChoices(p.messages),
      draft: (text: string) => draftRef.current(text),
      code: p.code,
      busy: p.busy || !!p.pending,
      choose: show,
      chat: () => modeRef.current?.(false),
    }),
    [forecast, last, p.messages, p.code, p.busy, p.pending, show, p.state.stepsFor],
  )
  const news = useMemo(() => (p.error ? null : latestNews(p.posts)), [p.error, p.posts])
  if (!p.nav) return <>{p.children}</>
  const greeting = greetingFor(new Date(now), new Date(now).getDate())
  const first = p.name !== 'Jarvis' ? p.name.trim().split(/\s+/)[0] : ''
  const count = p.posts?.filter((x) => !x.foraeldet && !x.kan_afgoere).length
  return (
    <>
      <CompanionStage
        home={home}
        launch={p.state.launch}
        active={p.nav.active && !p.state.panel}
        shaded={!!p.state.panel}
        bottom={p.bottom}
        header={
          <Header
            home={home}
            code={p.code}
            initial={first?.[0]?.toUpperCase() || 'J'}
            menu={() => show('profile')}
            back={back}
            profile={() => show('profile')}
            busy={p.busy}
            mode={(code) => {
              begin()
              if (code !== p.code) p.mode?.(code)
            }}
          />
        }
        greeting={first ? greeting.hello + ', ' + first : greeting.hello}
        intro={weatherIntro(forecast, now, p.state.city) ?? greeting.line}
        city={p.state.city}
        weather={forecast}
        age={forecast ? Math.max(0, Math.floor((now - forecast.at) / 60000)) : undefined}
        onWeather={() => show('weather')}
        news={news?.titel ?? 'Aktivitet'}
        description={
          news
            ? news.tekst.replace(/\s+/g, ' ')
            : p.error
              ? 'Kunne ikke hente aktivitet · prøv igen'
              : count === 1
                ? '1 åben notifikation'
                : count
                  ? count + ' åbne notifikationer'
                  : 'Se beskeder og opgaver'
        }
        inbox={() => {
          if (!news) return p.action('activity')
          p.state.setNewsId(news.id)
          show('news')
        }}
        subject={p.subject || 'Åbn samtalen'}
        setup={() => show('first')}
        compare={() => show('start')}
        resume={begin}
      >
        <View
          style={{ flex: 1, backgroundColor: theme.scheme === 'light' ? theme.color.bg0 : 'transparent' }}
        >
          <ConversationContext.Provider value={reply}>{p.children}</ConversationContext.Provider>
          {!home && !p.busy && !p.pending && p.messages.length === 0 && (
            <Suggestions code={p.code} bottom={p.bottom} city={p.state.city} draft={p.draft} />
          )}
        </View>
      </CompanionStage>
      <Tools p={p} weatherCity={forecast?.city} />
    </>
  )
}
