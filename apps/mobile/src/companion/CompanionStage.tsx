import { memo, useEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import {
  AccessibilityInfo,
  Animated,
  AppState,
  Easing,
  Pressable,
  requireNativeComponent,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
  type ViewProps,
} from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import Svg, { Defs, LinearGradient, Path, RadialGradient, Rect, Stop, SvgXml } from 'react-native-svg'
import {
  ArrowLeft,
  ArrowUpRight,
  ChevronRight,
  Bell, Briefcase, Globe, Activity, SquarePen,
  MapPin,
  MessageCircle,
  type LucideIcon,
} from 'lucide-react-native'
import { useTheme, useStyles, type Theme } from '../theme/ThemeContext'
import { weatherLandscape } from './landscape'
import { degrees, type Forecast } from './weather'

const Wave = requireNativeComponent<ViewProps & { moving: boolean; compact: boolean }>('JarvisCompanionWave')
const clamp = (n: number, min: number, max: number) => Math.min(max, Math.max(min, n))
const white = '#f2f6f5'

// A single preference read serves the stage, sheets and forecast cells. Never
// hold a modal invisible while waiting for an Android bridge callback.
let animate = false
let stopMotion: (() => void) | undefined
const listeners = new Set<() => void>()
function subscribeMotion(listener: () => void) {
  listeners.add(listener)
  if (!stopMotion) {
    let current = true
    let changed = false
    const update = (reduced: boolean) => {
      if (!current || animate === !reduced) return
      animate = !reduced
      listeners.forEach(notify => notify())
    }
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', reduced => {
      changed = true
      update(reduced)
    })
    void AccessibilityInfo.isReduceMotionEnabled().then(v => {
      if (!changed) update(v)
    }).catch(() => {})
    stopMotion = () => { current = false; sub?.remove(); animate = false }
  }
  return () => {
    listeners.delete(listener)
    if (!listeners.size) {
      stopMotion?.()
      stopMotion = undefined
    }
  }
}
const motionSnapshot = () => animate
export function useMotion() {
  return useSyncExternalStore(subscribeMotion, motionSnapshot)
}

function useProgress(home: boolean, ms: number, motion: boolean) {
  const [value] = useState(() => new Animated.Value(home ? 0 : 1))
  const previous = useRef(home)
  useEffect(() => {
    const target = home ? 0 : 1
    const changed = previous.current !== home
    previous.current = home
    if (!motion || !changed) {
      value.setValue(target)
      return
    }
    const a = Animated.timing(value, {
      toValue: target,
      duration: ms,
      useNativeDriver: true,
      easing: ms === 630 ? Easing.bezier(0.2, 0.72, 0.24, 1) : Easing.bezier(0.22, 0.7, 0.2, 1),
    })
    a.start()
    return () => a.stop()
  }, [home, ms, motion, value])
  return value
}

export function Header({
  home,
  code,
  initial,
  menu,
  back,
  mode,
  profile,
  busy,
}: {
  home: boolean
  code: boolean
  initial: string
  menu: () => void
  back: () => void
  mode: (code: boolean) => void
  profile: () => void
  busy?: boolean
}) {
  const { width, height } = useWindowDimensions()
  const s = useStyles(styles)
  const { color } = useTheme()
  return (
    <View
      style={[
        s.head,
        height <= 540 && { paddingTop: 5 },
        { paddingHorizontal: clamp(width * 0.055, 17, 26) },
      ]}
    >
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={home ? 'Menu' : 'Til start'}
        onPress={home ? menu : back}
        onLongPress={home ? undefined : menu}
        style={s.circle}
        hitSlop={7}
        android_ripple={{ color: color.accentGhost, radius: 20 }}
        testID="topbar-venstre"
      >
        {home ? (
          <Svg pointerEvents="none" width={21} height={21} viewBox="0 0 24 24">
            <Path d="M3 6h18M3 12h13M3 18h8" stroke={color.fg1} strokeWidth={1.8} strokeLinecap="round" />
          </Svg>
        ) : (
          <ArrowLeft size={21} color={color.fg1} />
        )}
      </Pressable>
      <View style={s.pill} testID="topbar-segment">
        {['Chat', 'Code'].map((label, i) => {
          const selected = (i === 1) === code
          return (
            <Pressable
              key={label}
              accessibilityRole="tab"
              accessibilityState={{ selected }}
              hitSlop={{ top: 5, bottom: 5, left: i === 0 ? 4 : 0, right: i === 1 ? 4 : 0 }}
              android_ripple={{ color: color.accentGhost, radius: 22 }}
              style={[s.tab, selected && s.active, { paddingHorizontal: width < 340 ? 14 : 22, minWidth: width >= 360 ? 78 : 0 }]}
              onPress={() => mode(i === 1)}
            >
              <Text
                maxFontSizeMultiplier={1.35}
                style={[s.tabText, { color: selected ? color.fg1 : color.fg2 }]}
              >
                {label}
              </Text>
            </Pressable>
          )
        })}
      </View>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={busy ? 'Profil og indstillinger · arbejder' : 'Profil og indstillinger'}
        onPress={profile}
        style={[s.circle, s.avatar]}
        hitSlop={7}
        android_ripple={{ color: color.accentGhost, radius: 20 }}
        testID="topbar-mere"
      >
        <Text style={{ color: color.accentText, fontWeight: '600', fontSize: 15 }}>{initial}</Text>
        {busy && <View style={s.busy} />}
      </Pressable>
    </View>
  )
}

export function ActionRow({
  icon: Icon,
  title,
  detail,
  action,
  small = false,
  spacious = false,
  divider = false,
}: {
  icon: LucideIcon
  title: string
  detail: string
  action: () => void
  spacious?: boolean
  divider?: boolean
  small?: boolean
}) {
  const s = useStyles(styles)
  const { color } = useTheme()
  return (
    <Pressable
      accessibilityRole="button"
      onPress={action}
      android_ripple={{ color: color.accentGhost }}
      style={({ pressed }) => [
        s.line,
        divider && { borderTopWidth: 1, borderTopColor: color.glassLine },
        { paddingVertical: small ? 12 : spacious ? 18 : 13, transform: [{ scale: pressed ? 0.97 : 1 }] },
      ]}
    >
      <View style={s.icon}>
        <Icon size={21} strokeWidth={1.8} color={color.accentText} />
      </View>
      <View style={{ flex: 1 }}>
        <Text numberOfLines={2} style={s.label}>
          {title}
        </Text>
        {!!detail && (
          <Text numberOfLines={2} style={s.detail}>
            {detail}
          </Text>
        )}
      </View>
      <ChevronRight color={color.fg3} size={17} />
    </Pressable>
  )
}

const WeatherScene = memo(function WeatherScene({ night, description }: { night?: boolean; description?: string }) {
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill}>
      <SvgXml width="100%" height="100%" xml={weatherLandscape(night, description)} />
    </View>
  )
})

export function WeatherCard({
  city,
  weather,
  open,
  small,
  age, weatherStatus,
}: {
  city?: string
  weather?: Forecast | null
  open: () => void
  small: boolean
  age?: number
  weatherStatus?: string
}) {
  const s = useStyles(styles)
  const desc = weather?.description
  return (
    <Pressable
      accessibilityRole="button"
      onPress={open}
      android_ripple={{ color: '#ffffff22', foreground: true }}
      testID="companion-weather"
      style={[s.sky, small && { minHeight: 114, paddingHorizontal: 16, paddingVertical: 13 }]}
    >
      <WeatherScene night={weather?.night} description={desc} />
      <View style={{ flexDirection: 'row', gap: 5, alignItems: 'center', paddingRight: 28 }}>
        <MapPin color={white} size={15} />
        <Text numberOfLines={1} style={{ color: white, fontSize: 13, fontWeight: '500', flexShrink: 1 }}>
          {weather?.city || city || 'Vejret'}
          {age != null && age > 0 && weather ? ' · ' + age + ' min.' : ''}
        </Text>
      </View>
      <Text
        style={[
          s.temp,
          small && { fontSize: 35, lineHeight: 44 },
          !weather && { fontSize: 28, letterSpacing: -0.9 },
        ]}
      >
        {weather ? degrees(weather.now) : weatherStatus ? 'Vejret' : city ? 'Se vejret' : 'Vælg by'}
      </Text>
      <Text style={{ color: '#dfede9', fontSize: 13, lineHeight: 19 }}>
        {weather
          ? [
              desc && desc[0]!.toUpperCase() + desc.slice(1),
              weather.feels != null ? 'føles som ' + degrees(weather.feels) : '',
            ]
              .filter(Boolean)
              .join(' · ')
          : weatherStatus || (city ? 'Tryk for at vise vejret her' : 'Vælg en by til startskærmen')}
      </Text>
      <View style={s.open}>
        <ArrowUpRight size={16} color={white} />
      </View>
    </Pressable>
  )
}

interface StageProps {
  home: boolean
  active: boolean
  shaded?: boolean
  launch: number
  bottom: number
  children: ReactNode
  mail?: ReactNode
  header: ReactNode
  greeting: string
  intro: string
  city?: string
  weather: Forecast | null
  age?: number
  weatherStatus?: string
  onWeather: () => void
  news: string
  description: string
  inbox: () => void
  subject: string
  resume: () => void
  work?: () => void
  jobs?: () => void
  browser?: () => void
  approvals?: () => void
  pendingWork?: number
  newChat?: () => void
  resumeTitle?: string
}
export function CompanionStage(p: StageProps) {
  const s = useStyles(styles)
  const { color, scheme } = useTheme()
  const halo = scheme === 'light' ? '#e2f5ef' : '#112325'
  const { height, width: w } = useWindowDimensions()
  const insets = useSafeAreaInsets()
  const h = Math.max(0, height - insets.top - insets.bottom)
  const small = h <= 745,
    medium = h <= 855
  const waveH = h <= 540 ? 86 : small ? h * 0.17 : medium ? h * 0.19 : Math.min(232, h * 0.23)
  const font = clamp(w * 0.077, 28, 37)
  const motion = useMotion()
  const [appear] = useState(() => new Animated.Value(1))
  const lastLaunch = useRef(p.launch)
  useEffect(() => {
    const changed = lastLaunch.current !== p.launch
    lastLaunch.current = p.launch
    if (!motion || !changed) {
      appear.setValue(1)
      return
    }
    appear.setValue(0)
    const anim = Animated.timing(appear, {
      toValue: 1, duration: 450, useNativeDriver: true, easing: Easing.linear,
    })
    anim.start()
    return () => anim.stop()
  }, [appear, motion, p.launch])
  const [foreground, front] = useState(AppState.currentState === 'active')
  useEffect(() => {
    const sub = AppState.addEventListener('change', (a) => front(a === 'active'))
    return () => sub.remove()
  }, [])
  // Android can dispatch touches to a transparent native ScrollView, even
  // with pointerEvents on the scroll container. Block its whole subtree
  // while leaving home and remove it entirely once the fade is over.
  const [leavingHome, keepHome] = useState(p.home)
  const fadeMs = 320
  useEffect(() => {
    if (p.home || !motion) {
      keepHome(p.home)
      return
    }
    const timer = setTimeout(() => keepHome(false), fadeMs)
    return () => clearTimeout(timer)
  }, [p.home, motion])
  const fade = useProgress(p.home, fadeMs, motion),
    slide = useProgress(p.home, 480, motion),
    ribbon = useProgress(p.home, 630, motion)
  const [scroll] = useState(() => new Animated.Value(0))
  const homeRef = useRef<import('react-native').ScrollView>(null)
  useEffect(() => {
    if (p.home) {
      scroll.setValue(0)
      homeRef.current?.scrollTo({ y: 0, animated: false })
    }
  }, [p.home, scroll])
  // Keep the native animation graph attached while chat tokens arrive.
  const transition = useMemo(() => {
    const shift = (v: Animated.Value, a: number, b: number) =>
      v.interpolate({ inputRange: [0, 1], outputRange: [a, b] })
    const chatOpacity = fade.interpolate({ inputRange: [0, 0.48, 1], outputRange: [0, 0, 1] })
    return {
      stage: { opacity: shift(appear, 0.15, 1), transform: [{ scale: shift(appear, 0.97, 1) }] },
      chat: { opacity: chatOpacity, transform: [{ translateY: shift(slide, 22, 0) }] },
      mask: { opacity: chatOpacity },
      home: {
        opacity: fade.interpolate({ inputRange: [0, 0.48, 1], outputRange: [1, 0, 0] }),
        transform: [{ translateY: shift(slide, 0, -28) }, { scale: shift(slide, 1, 0.97) }],
      },
      waveOpacity: scroll.interpolate({ inputRange: [0, 75], outputRange: [1, 0], extrapolate: 'clamp' }),
      waveTransform: [
        { translateY: shift(ribbon, 0, 17 - waveH / 2) },
        { scaleX: shift(ribbon, 1, 0.24) },
        { scaleY: shift(ribbon, 1, 0.21) },
      ],
    }
  }, [appear, fade, ribbon, scroll, slide, waveH])
  const onScroll = useMemo(
    () => Animated.event([{ nativeEvent: { contentOffset: { y: scroll } } }], { useNativeDriver: true }),
    [scroll],
  )
  return (
    <Animated.View style={[s.stage, p.shaded && { filter: [{ blur: 5 }] }, transition.stage]}>
      <View pointerEvents="none" style={StyleSheet.absoluteFill}>
        <Svg width="100%" height="100%">
          <Defs>
            <RadialGradient id="halo" cx="50%" cy="20%" rx="85%" ry="43%" fx="50%" fy="20%">
              <Stop offset="0" stopColor={halo} />
              <Stop offset="1" stopColor={color.bg0} />
            </RadialGradient>
          </Defs>
          <Rect width="100%" height="100%" fill="url(#halo)" />
        </Svg>
      </View>
      {p.header}
      <View style={{ flex: 1, overflow: 'hidden' }}>
        <Animated.View
          pointerEvents={p.home ? 'none' : 'auto'}
          accessibilityElementsHidden={p.home}
          importantForAccessibility={p.home ? 'no-hide-descendants' : 'auto'}
          style={[
            StyleSheet.absoluteFill,
            // Lad den udgående tekst forsvinde, før næste lag bliver synligt.
            transition.chat,
          ]}
        >
          {p.children}
        </Animated.View>
        {(p.home || leavingHome) && (
          <View
            style={StyleSheet.absoluteFill}
            collapsable={false}
            pointerEvents={p.home ? 'auto' : 'none'}
            importantForAccessibility={p.home ? 'auto' : 'no-hide-descendants'}
          >
            <Animated.ScrollView
              ref={homeRef}
              onScroll={onScroll}
              scrollEventThrottle={16}
              pointerEvents={p.home ? 'auto' : 'none'}
              importantForAccessibility={p.home ? 'auto' : 'no-hide-descendants'}
              showsVerticalScrollIndicator={false}
              keyboardShouldPersistTaps="always"
              keyboardDismissMode="on-drag"
              removeClippedSubviews={false}
              style={[
                StyleSheet.absoluteFill,
                { bottom: p.bottom },
                transition.home,
              ]}
              contentContainerStyle={{
                flexGrow: 1,
                paddingHorizontal: clamp(w * 0.055, 17, 26),
                paddingBottom: 14,
              }}
            >
              <View
                testID={p.home ? 'greeting-hero' : undefined}
                style={{
                  alignItems: 'center',
                  marginTop: h <= 540 ? 76 : Math.min(213, h * (small ? 0.125 : medium ? 0.15 : 0.175)),
                  marginBottom: small ? 16 : medium ? 20 : Math.min(h * 0.038, 36),
                }}
              >
                <Text
                  accessibilityRole="header"
                  style={[
                    s.greeting,
                    { fontSize: font, lineHeight: font * 1.2, marginBottom: small ? 6 : 11 },
                  ]}
                >
                  {p.greeting}
                </Text>
                <Text
                  textBreakStrategy="balanced"
                  android_hyphenationFrequency="none"
                  style={[s.intro, small && { fontSize: 15, lineHeight: 23 }]}
                >
                  {p.intro}
                </Text>
              </View>
              <WeatherCard weatherStatus={p.weatherStatus} city={p.city} small={small} weather={p.weather} open={p.onWeather} age={p.age} />
              {p.mail}
              <ActionRow
                icon={Bell}
                title={p.pendingWork && p.approvals ? 'Afventer dig' : p.news}
                detail={p.pendingWork && p.approvals
                  ? p.pendingWork === 1 ? '1 beslutning i Arbejde' : p.pendingWork + ' beslutninger i Arbejde'
                  : p.description}
                action={p.pendingWork && p.approvals ? p.approvals : p.inbox}
                small={small}
                spacious={!medium}
              />
              <View style={s.rule} />
              <ActionRow
                icon={MessageCircle}
                title={p.resumeTitle || 'Fortsæt samtalen'}
                detail={p.subject}
                action={p.resume}
                small={small}
                spacious={!medium}
              />
              {p.work && (
                <View style={s.tail}>
                  {[
                    { Icon: SquarePen, label: 'Ny samtale', press: p.newChat },
                    { Icon: Briefcase, label: 'Arbejde', press: p.work },
                    { Icon: Activity, label: 'Jobs', press: p.jobs },
                    { Icon: Globe, label: 'Browser', press: p.browser },
                  ].map(({ Icon, label, press }) => press && (
                    <Pressable key={label} accessibilityRole="button" onPress={press}
                      style={({ pressed }) => [s.link, pressed && { backgroundColor: color.accentGhost }]}>
                      <Icon size={20} color={color.accentText} strokeWidth={1.8} />
                      <Text style={{ color: color.fg2, fontSize: 12, textAlign: 'center' }}>{label}</Text>
                    </Pressable>
                  ))}
                </View>
              )}
            </Animated.ScrollView>
          </View>
        )}
        <Animated.View
          pointerEvents="none"
          style={[s.mask, transition.mask]}
        >
          <Svg width="100%" height="100%">
            <Defs>
              <LinearGradient id="edge" x1="0%" x2="0%" y1="0%" y2="100%">
                <Stop offset=".58" stopColor={halo} />
                <Stop offset="1" stopColor={halo} stopOpacity={0} />
              </LinearGradient>
            </Defs>
            <Rect width="100%" height="100%" fill="url(#edge)" />
          </Svg>
        </Animated.View>
        <Animated.View
          pointerEvents="none"
          style={{
            position: 'absolute',
            top: 0,
            width: '100%',
            height: waveH,
            opacity: p.home ? transition.waveOpacity : 1,
            transform: transition.waveTransform,
          }}
        >
          <Wave compact={!p.home && !leavingHome} pointerEvents="none" style={{ flex: 1 }} moving={foreground && motion && p.active} />
        </Animated.View>
      </View>
    </Animated.View>
  )
}

const styles = ({ color: c }: Theme) => StyleSheet.create({
  stage: { flex: 1, backgroundColor: c.bg0 },
  head: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingTop: 10,
    paddingBottom: 8,
  },
  circle: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 20,
    borderWidth: 1,
    borderColor: c.glassLine,
    backgroundColor: c.glassFill,
  },
  avatar: { backgroundColor: c.accentGhost, borderColor: c.accentDim },
  busy: {
    position: 'absolute',
    right: 0,
    top: 0,
    backgroundColor: c.accent,
    borderRadius: 4,
    height: 8,
    width: 8,
  },
  pill: {
    flexDirection: 'row',
    padding: 3,
    borderRadius: 28,
    backgroundColor: c.segmentTrack,
    borderWidth: 1,
    borderColor: c.glassLine,
  },
  tab: { alignItems: 'center', paddingHorizontal: 22, paddingVertical: 8, borderRadius: 24 },
  active: { backgroundColor: c.segmentActive, elevation: 2 },
  tabText: { fontSize: 14, fontWeight: '600', lineHeight: 20, includeFontPadding: false },
  greeting: {
    color: c.fg1,
    fontWeight: '700',
    textAlign: 'center',
    letterSpacing: -0.85,
    marginBottom: 11,
    includeFontPadding: false,
  },
  intro: { color: c.fg2, fontSize: 16, lineHeight: 24.32, textAlign: 'center', maxWidth: 250 },
  sky: {
    backgroundColor: '#1a363c',
    borderRadius: 23,
    minHeight: 135,
    paddingVertical: 17,
    paddingHorizontal: 18,
    overflow: 'hidden',
    justifyContent: 'center',
  },
  temp: {
    color: white,
    fontWeight: '600',
    fontSize: 41,
    lineHeight: 53,
    letterSpacing: -1.8,
    includeFontPadding: false,
  },
  open: {
    position: 'absolute',
    right: 13,
    top: 13,
    width: 30,
    height: 30,
    borderRadius: 15,
    backgroundColor: '#10232b55',
    alignItems: 'center',
    justifyContent: 'center',
  },
  line: { flexDirection: 'row', alignItems: 'center', gap: 14, minHeight: 66, paddingHorizontal: 3 },
  tail: {
    marginTop: 'auto', paddingTop: 12, flexDirection: 'row', gap: 4, alignItems: 'stretch',
  },
  link: {
    flex: 1, alignItems: 'center', justifyContent: 'center', paddingVertical: 11,
    borderRadius: 18, backgroundColor: c.glassFill, gap: 6,
  },
  rule: { height: 1, backgroundColor: c.glassLine },
  label: { fontSize: 15, lineHeight: 22, fontWeight: '600', color: c.fg1 },
  detail: { fontSize: 13, lineHeight: 19, color: c.fg2, marginTop: 3 },
  icon: {
    height: 40,
    width: 40,
    borderRadius: 20,
    backgroundColor: c.accentGhost,
    alignItems: 'center',
    justifyContent: 'center',
  },
  mask: { height: 44, position: 'absolute', top: 0, width: '100%' },
})
