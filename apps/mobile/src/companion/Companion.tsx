import { useState, useCallback, useEffect, useRef, useMemo, type ReactNode } from 'react'
import { ActivityIndicator, AppState, Keyboard, Text, TextInput, View } from 'react-native'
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
  Globe,
  Bell,
  Activity,
  MessagesSquare,
} from 'lucide-react-native'
import { useTheme } from '../theme/ThemeContext'
import { greetingFor } from '../lib/greeting'
import type { ApiConfig, ChatMessage } from '../lib/types'
import { ContextRing } from '../components/ContextRing'
import type { ContextUsage, Notifikation } from '../lib/apiClient'
import type { Tilladelse } from '../lib/onboarding'
import { alleredeGivneTilladelser } from '../lib/permissionRequests'
import { CompanionStage, ActionRow, Header } from './CompanionStage'
import { Sheet, Choice, Access, useSheetStyles } from './Sheet'
import { AudioSettings } from './AudioSettings'
import { ImportantMail } from './ImportantMail'
import { useHomeWeather } from './useHomeWeather'
import { degrees, latestWeather, weatherIntro, type Forecast } from './weather'
import { ConversationContext, Hours, Suggestions } from './Conversation'
import { latestNews, News } from './News'
import { followUps } from './followUps'

export type Navigation = {
  remoteOnly?: boolean
  pendingWork?: number
  approvals?: () => void
  jobs?: () => void
  browser?: () => void
  active: boolean
  work: () => void
  more: () => void
  push: () => void
}
type Panel =
  | 'options'
  | 'profile'
  | 'audio'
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
  | 'newChat'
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

export function useCompanion(config: ApiConfig | null, enabled: boolean, active = true) {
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
  const [liveCity, enableCity] = useState(false)
  const [storage, setStorage] = useState('')
  const weather = useHomeWeather(config, liveCity ? city : '', enabled && active && (home || panel === 'weather'), storage)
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
      enableCity(pref.liveCity === true)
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
  const save = (useRecent: boolean, location: string, live = liveCity && location === city) => {
    enableCity(live)
    setRecent(useRecent)
    setCity(location)
    if (!storage) {
      setFailed(true)
      return
    }
    write.current = write.current
      .then(() => Store.setItemAsync(storage, JSON.stringify({ recent: useRecent, city: location, liveCity: live })))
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
    config, home,
    begin,
    back,
    show,
    panel,
    recent,
    launch,
    animateLaunch: () => replay((n) => n + 1),
    city, liveCity, weather,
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
  audioBusy?: boolean
  nav?: Navigation
  state: ReturnType<typeof useCompanion>
  name: string
  code: boolean
  busy: boolean
  pending?: boolean
  loading?: boolean
  bottom: number
  messages: ChatMessage[]
  subject?: string
  hasSession?: boolean
  canStart?: boolean
  posts: Notifikation[] | null
  error: boolean
  action: (a: Action) => void
  mode?: (code: boolean) => void
  draft: (value: string) => void
  children: ReactNode
}

function Weather({ p, chat }: { p: Props; chat: Forecast | null }) {
  const ui = useSheetStyles()
  const { color } = useTheme()
  const { city, recent, save, show, begin } = p.state
  const { liveCity, weather } = p.state
  const forecast = p.state.home && liveCity ? weather.data : chat ?? weather.data
  const [value, set] = useState(city || forecast?.city || '')
  const ask = () => {
    if (!value.trim()) return
    show(null)
    begin()
    p.draft('Vis mig vejret i ' + value.trim() + ' nu og de næste 12 timer.')
  }
  return (
    <Sheet title="Vejret" close={() => show(null)}>
      {forecast && (
        <>
          <Text style={ui.body}>
            {forecast.city} · {degrees(forecast.now)} · {forecast.description}
          </Text>
          <Hours weather={forecast} />
          {(forecast.wind != null || forecast.humidity != null) && (
            <Text style={ui.body}>{[
              forecast.wind != null && 'Vind ' + forecast.wind.toFixed(1).replace('.', ',') + ' m/s',
              forecast.humidity != null && 'Luftfugtighed ' + forecast.humidity + '%',
            ].filter(Boolean).join(' · ')}</Text>
          )}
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
        Vælg en by til startskærmen. Jarvis henter vejret fra OpenWeatherMap uden at bruge GPS eller sende en chatbesked.
      </Text>
      <TextInput
        accessibilityLabel="By"
        placeholder="By"
        placeholderTextColor={color.fg3}
        value={value}
        onChangeText={set}
        maxLength={100}
        style={{ fontSize: 16, color: color.fg1, padding: 14, backgroundColor: color.bg3, borderRadius: 18 }}
      />
      {liveCity && weather.failed && <Text accessibilityRole="alert" style={ui.body}>Vejret kunne ikke opdateres. Tjek bynavnet og forbindelsen.</Text>}
      <Choice title={liveCity && city === value.trim() ? 'Opdatér vejret' : 'Vis vejret på startskærmen'}
        disabled={!value.trim()} action={() => {
          if (liveCity && city === value.trim()) weather.retry()
          else save(recent, value.trim(), true)
          show(null)
          p.state.back()
        }} />
      {!p.code && <Choice secondary title="Spørg i samtalen" action={ask} disabled={!value.trim() || p.loading} />}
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

function Tools({ p, forecast }: { p: Props; forecast: Forecast | null }) {
  const weatherCity = forecast?.city
  const ui = useSheetStyles()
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
    if (['gallery', 'files', 'extras', 'call', 'kamera', 'lokation', 'mikrofon', 'newChat'].includes(a)) begin()
    p.action(a)
  }
  const use = (k: Tilladelse) => () => {
    close()
    void access(k, run(k))
  }
  switch (panel) {
    case 'audio':
      return p.state.config ? <AudioSettings config={p.state.config} code={p.code} close={close}
        back={() => show('profile')} busy={p.busy || !!p.loading || !!p.audioBusy} /> : null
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
      return <Weather p={p} chat={forecast} />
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
          {failed && (
            <Text accessibilityRole="alert" style={ui.body}>
              Kunne ikke gemme valget på telefonen.
            </Text>
          )}
        </Sheet>
      )
    case 'plus':
      return (
        <Sheet title="Tilføj til chatten" close={close}>
          <ActionRow icon={Camera} title="Kamera" detail="Tag et billede" action={use('kamera')} />
          <ActionRow divider icon={Image} title="Vælg billede" detail="" action={run('gallery')} />
          <ActionRow divider icon={FileText} title="Vedhæft fil" detail="" action={run('files')} />
          <ActionRow divider icon={MapPin} title="Placering" detail="Føj dit område til kladden" action={use('lokation')} />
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
        <Sheet title={p.name && p.name !== 'Jarvis' ? 'Hej, ' + p.name.split(' ')[0] : 'Profil'} close={close}>
          <ActionRow icon={MessagesSquare} title="Samtaler" detail={p.subject || ''} action={run('menu')} />
          <ActionRow divider icon={SlidersHorizontal} title="Samtaleværktøjer" detail={p.code ? p.nav.remoteOnly ? 'Delt fra Desk · søgning og kontekst' : 'Model, arbejdsområde og godkendelser' : 'Søgning, model og visning'} action={() => show('options')} />
          {p.state.config && <ActionRow divider icon={Headphones} title="Tale og lyd" detail="Stemme, diktering og lydprøve" action={() => show('audio')} />}
          <ActionRow divider icon={Briefcase} title="Arbejde" detail="Opgaver, godkendelser og ændringer" action={() => { close(); p.nav?.work() }} />
          {p.nav.browser && <ActionRow divider icon={Globe} title="Delt browser" detail="" action={() => { close(); p.nav?.browser?.() }} />}
          <ActionRow divider icon={Bell} title="Aktivitet" detail="" action={run('activity')} />
          <ActionRow divider icon={House} title="Startskærm" detail={recent ? 'Direkte i chatten' : profileIntro(city || weatherCity, new Date().getHours())} action={() => show('start')} />
          <ActionRow divider icon={KeyRound} title="Adgange" detail="" action={() => show('access')} />
          <ActionRow divider icon={Settings} title="Indstillinger" detail="" action={run('settings')} />
        </Sheet>
      )
    case 'options':
      return (
        <Sheet title="Samtaleværktøjer" close={close} back={() => show('profile')}>
          <ActionRow icon={Search} title="Søg i samtalen" detail="" action={run('search')} />
          {p.nav.jobs && <ActionRow divider icon={Activity} title="Baggrundsjobs" detail="" action={() => { close(); p.nav?.jobs?.() }} />}
          <ActionRow icon={Sparkles} title="Model" detail="" action={run('model')} />
          {p.code && (
            <>
              <ContextRing brug={p.context ?? null} />
              {p.nav.remoteOnly ? <Text style={ui.body}>Arbejdsområde og godkendelser styres i Desk.</Text> : <>
              <ActionRow icon={Folder} title="Arbejdsområde" detail="" action={run('workspace')} />
              <ActionRow icon={Shield} title="Godkendelser" detail="" action={run('permissions')} />
              </>}
            </>
          )}
          {p.hasSession !== false && <ActionRow
            divider
            icon={SlidersHorizontal}
            title="Samtaleindstillinger"
            detail=""
            action={run('conversation')}
          />}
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
  }, [p.nav?.active])
  // The latest message may be newer than the last one-minute clock tick.
  const forecast = useMemo(
    () => (p.nav ? latestWeather(p.messages, Date.now()) : null),
    [!!p.nav, p.messages, now],
  )
  const homeWeather = p.state.liveCity ? p.state.weather.data :
    !p.state.city || p.state.city.toLowerCase() === forecast?.city.toLowerCase() ? forecast : null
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
      draft: (text: string) => draftRef.current(text),
      code: p.code,
      busy: p.busy || !!p.pending,
      choose: show,
      chat: () => modeRef.current?.(false),
    }),
    [forecast, last, p.messages, p.code, p.busy, p.pending, show, p.state.stepsFor],
  )
  const { news, count, preview } = useMemo(() => {
    const news = p.error ? null : latestNews(p.posts)
    const count = news || p.error ? 0 : p.posts?.reduce((n, post) =>
      !post.foraeldet && !post.kan_afgoere && post.slags !== 'release' ? n + 1 : n, 0)
    return { news, count, preview: news?.tekst.replace(/\s+/g, ' ') }
  }, [p.error, p.posts])
  if (!p.nav) return <>{p.children}</>
  const greeting = greetingFor(new Date(now), new Date(now).getDate())
  const first = p.name !== 'Jarvis' ? p.name.trim().split(/\s+/)[0] : ''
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
            menu={() => p.action('menu')}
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
        intro={weatherIntro(homeWeather ?? null, now, p.state.city) ?? greeting.line}
        city={p.state.city}
        weather={homeWeather ?? null}
        mail={<ImportantMail active={home && p.nav.active && !p.code}
          onDraft={text => { begin(); p.draft(text) }} />}
        weatherStatus={p.state.liveCity ? p.state.weather.failed ? 'Vejret er utilgængeligt · prøv igen' : 'Henter vejret …' : undefined}
        age={homeWeather ? Math.max(0, Math.floor((now - homeWeather.at) / 60000)) : undefined}
        onWeather={() => show('weather')}
        news={news?.titel ?? 'Aktivitet'}
        description={
          preview
            ? preview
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
        subject={p.subject || (p.hasSession === false ? p.code ? 'Slå Remote Control til i Desk' : 'Se forslag, eller skriv til Jarvis' : 'Åbn samtalen')}
        work={p.nav.work}
        jobs={p.nav.jobs}
        browser={p.nav.browser}
        pendingWork={p.nav.pendingWork}
        approvals={p.nav.approvals}
        newChat={!p.code && !p.busy && p.canStart && p.hasSession ? () => { begin(); p.action('newChat') } : undefined}
        resumeTitle={p.hasSession === false ? (p.code ? 'Se delte sessioner' : 'Start en samtale') : p.busy ? 'Jarvis arbejder' : 'Fortsæt samtalen'}
        resume={begin}
      >
        <View
          pointerEvents={home ? 'none' : 'box-none'}
          collapsable={false}
          style={{ flex: 1, backgroundColor: theme.scheme === 'light' ? theme.color.bg0 : 'transparent' }}
        >
          <ConversationContext.Provider value={reply}>{p.children}</ConversationContext.Provider>
          {!home && p.loading && !p.messages.length && (
            <ActivityIndicator pointerEvents="none" accessibilityLabel="Henter samtale" style={{ position: 'absolute', top: '30%', alignSelf: 'center' }} color={theme.color.accent} />
          )}
          {!home && !p.loading && !p.busy && !p.pending && (!p.code || p.hasSession !== false) && p.messages.length === 0 && (
            <Suggestions code={p.code} bottom={p.bottom} city={p.state.city} draft={p.draft} />
          )}
        </View>
      </CompanionStage>
      {p.state.panel && <Tools p={p} forecast={forecast} />}
    </>
  )
}
