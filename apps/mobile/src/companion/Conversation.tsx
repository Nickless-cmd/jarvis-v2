import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import {
  Animated,
  Easing,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
  useWindowDimensions,
} from 'react-native'
import { Cloud, CloudRain, CloudSnow, Sun, Moon, ArrowUpRight } from 'lucide-react-native'
import { forecastActions, type FollowUp, type Topic } from './followUps'
import { degrees, type Forecast } from './weather'
import { useMotion, WeatherCard } from './CompanionStage'

type Controls = {
  weather?: Forecast | null
  answerId?: string
  weatherId?: string
  weatherCardOnly?: string
  actions?: FollowUp[]
  draft?: (text: string) => void
  code: boolean
  busy: boolean
  choose: (action: Topic) => void
  chat: () => void
}
export const ConversationContext = createContext<Controls | null>(null)

function Appear({ delay, children, cell = false }: { delay: number; children: ReactNode; cell?: boolean }) {
  const s = useStyles(styles)
  const motion = useMotion()
  const [alpha] = useState(() => new Animated.Value(motion ? 0 : 1))
  useEffect(() => {
    if (!motion) return
    const a = Animated.timing(alpha, {
      toValue: 1,
      duration: 350,
      delay,
      easing: Easing.out(Easing.ease),
      useNativeDriver: true,
      isInteraction: false,
    })
    a.start()
    return () => a.stop()
  }, [motion, alpha, delay])
  return <Animated.View style={[cell && s.cell, { opacity: motion ? alpha : 1 }]}>{children}</Animated.View>
}

// One shared native animation, with the three phases from the demo. This
// placeholder only owns the time before the first block arrives.
export function WaitingForJarvis({ gutter }: { gutter: number }) {
  const s = useStyles(styles)
  const [phase] = useState(() => new Animated.Value(0))
  const reduced = !useMotion()
  useEffect(() => {
    if (reduced) return
    phase.setValue(0)
    const cycle = Animated.loop(Animated.timing(phase, {
      toValue: 1500, duration: 1500, easing: Easing.linear, useNativeDriver: true, isInteraction: false,
    }))
    cycle.start()
    return () => cycle.stop()
  }, [phase, reduced])
  return (
    <View accessible accessibilityLiveRegion="polite" style={[s.waiting, { marginHorizontal: gutter }]}>
      {[0, 400, 200].map(offset => (
        <Animated.View key={offset} style={[s.bar, !reduced && {
          transform: [{ scaleY: phase.interpolate({
            inputRange: [-offset, 750 - offset, 1500 - offset, 2250 - offset],
            outputRange: [1, 0.28, 1, 0.28],
          }) }],
        }]} />
      ))}
      <Text style={s.waitText}>Et øjeblik …</Text>
    </View>
  )
}

export function Hours({ weather }: { weather: Forecast }) {
  const s = useStyles(styles)
  if (!weather.hours.length) return null
  return (
    <View style={s.hours}>
      {weather.hours.map((h, i) => {
        const Icon = /regn|rain|byger|drizzle/i.test(h.description)
          ? CloudRain
          : /sne|snow/i.test(h.description)
            ? CloudSnow
            : /sol|klar|clear/i.test(h.description)
              ? h.night ? Moon : Sun
              : Cloud
        return (
          <Appear key={h.time + '-' + i} delay={100 + i * 88} cell>
            <Text style={s.hour}>Kl. {h.time}</Text>
            <Icon
              size={22}
              style={{ marginVertical: 8 }}
              color={Icon === CloudRain || Icon === CloudSnow ? '#92c6fb' : '#f2cb8e'}
              accessibilityLabel={h.description || undefined}
            />
            <Text style={s.degree}>{degrees(h.value)}</Text>
            {h.chance != null && <Text style={s.hour} accessibilityLabel={h.chance + ' procent risiko for nedbør'}>{h.chance}%</Text>}
          </Appear>
        )
      })}
    </View>
  )
}

function Chip({ title, press }: { title: string; press: () => void }) {
  const s = useStyles(styles)
  return (
    <Pressable
      accessibilityRole="button"
      onPress={press}
      style={({ pressed }) => [s.chip, pressed && s.pressed]}
    >
      <Text style={s.chipText}>{title}</Text>
    </Pressable>
  )
}

// This wraps just the final persisted answer, never a partial step, a
// rehydrated tool row, or individual text fragments from the live stream.
export function CompanionReply({ id, children }: { id: string; children: ReactNode }) {
  const s = useStyles(styles)
  const ctx = useContext(ConversationContext)
  const { height, width } = useWindowDimensions()
  const [hidden, hide] = useState<string>()
  if (!ctx) return <>{children}</>
  const weather = !ctx.code && ctx.weatherId === id ? ctx.weather : null
  const actions = (ctx.actions?.length
    ? ctx.actions
    : ctx.code
      ? [{ kind: 'chat', title: 'Til Chat' } as const]
      : weather
        ? forecastActions
        : [])
  const useAction = (action: FollowUp) => {
    switch (action.kind) {
      case 'panel':
        ctx.choose(action.target)
        break
      case 'draft':
        ctx.draft?.(action.text)
        hide(id)
        break
      case 'chat':
        ctx.chat()
        break
      case 'dismiss':
        hide(id)
        break
    }
  }
  const shortcuts = !ctx.busy && ctx.answerId === id && hidden !== id
  const horizontal = { marginHorizontal: Math.max(17, Math.min(26, width * 0.055)) }
  if (!weather && !(shortcuts && actions.length)) return <>{children}</>
  // An inverted FlatList reverses siblings at the cell boundary. Keep the
  // forecast, text and actions inside one native container in reading order.
  return (
    <View collapsable={false} testID="companion-reply">
      {weather && (
        <View testID="answer-weather" style={horizontal}>
          <Appear delay={0}>
            <WeatherCard weather={weather} small={height <= 745} open={() => ctx.choose('weather')} />
          </Appear>
          <Hours weather={weather} />
        </View>
      )}
      {children}
      {shortcuts && actions.length > 0 && (
        <View style={horizontal}>
          <Appear delay={weather ? 720 : 0}>
            <View style={[s.chips, ctx.code && { marginTop: 5 }]}>
              {actions.map((action) => (
                <Chip key={action.title} title={action.title} press={() => useAction(action)} />
              ))}
            </View>
          </Appear>
        </View>
      )}
    </View>
  )
}

const prompts = {
  chat: [
    ['🗞️', 'Dagens nyheder', 'Få et kort overblik', 'Hvad er dagens vigtigste nyheder?'],
    ['🌤️', 'Vejret', 'Se vejret for dit område', 'Hvordan ser vejret ud de næste 12 timer?'],
    ['🔎', 'Undersøg et emne', 'Sammenlign kilder og konklusioner', 'Hjælp mig med at undersøge '],
    ['💬', 'Tal det igennem', 'Få et andet blik på en idé', 'Jeg vil gerne vende en idé med dig. '],
    [
      '🧩',
      'Seneste ændringer',
      'Få overblik over arbejdet i Code',
      'Gennemgå de seneste ændringer fra Code.',
    ],
  ],
  code: [
    [
      '🔎',
      'Gennemgå ændringer',
      'Find fejl og manglende tests',
      'Gennemgå mine aktuelle ændringer og peg på mulige fejl.',
    ],
    [
      '🧪',
      'Find relevante tests',
      'Se hvad der dækker ændringerne',
      'Hvilke tests dækker ændringerne i dette arbejdsområde?',
    ],
    ['🧭', 'Forstå koden', 'Følg en funktion gennem projektet', 'Hjælp mig med at forstå '],
  ],
} as const

export function Suggestions({
  code,
  draft,
  city,
  bottom,
}: {
  code: boolean
  draft: (value: string) => void
  city: string
  bottom: number
}) {
  const s = useStyles(styles)
  const { color } = useTheme()
  const { width, fontScale } = useWindowDimensions()
  // Padding lives inside the ScrollView's touch surface. Keep that surface
  // below the Desk picker (34 inset + 44 minimum row + 11 border/padding).
  const top = code ? 45 + Math.max(44, Math.ceil(40 * fontScale)) : 52
  return (
    <ScrollView
      testID="start-suggestions"
      keyboardShouldPersistTaps="always"
      keyboardDismissMode="on-drag"
      style={[StyleSheet.absoluteFill, { top, bottom }]}
      contentContainerStyle={{
        paddingTop: code ? 12 : 0,
        paddingBottom: 14,
        paddingHorizontal: Math.max(17, Math.min(26, width * 0.055)),
        gap: 10,
      }}
    >
      {prompts[code ? 'code' : 'chat'].map(([icon, title, description, prompt]) => (
        <Pressable
          key={title}
          accessibilityRole="button"
          accessibilityHint="Føj til kladden"
          style={({ pressed }) => [s.suggestion, pressed && s.pressed]}
          onPress={() =>
            draft(
              title === 'Vejret' && city ? 'Hvordan ser vejret ud i ' + city + ' de næste 12 timer?' : prompt,
            )
          }
        >
          <Text style={{ fontSize: 21 }}>{icon}</Text>
          <View style={{ flex: 1 }}>
            <Text style={s.title}>{title}</Text>
            <Text style={s.description}>{description}</Text>
          </View>
          <ArrowUpRight size={17} color={color.accentText} />
        </Pressable>
      ))}
    </ScrollView>
  )
}

const styles = ({color:c}:Theme) => StyleSheet.create({
  waiting: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingVertical: 6 },
  bar: { width: 4, height: 15, borderRadius: 4, backgroundColor: c.accent },
  waitText: { marginLeft: 6, color: c.fg2, fontSize: 14, lineHeight: 22 },
  hours: { flexDirection: 'row', gap: 6, marginTop: 7, marginBottom: 14 },
  cell: { flex: 1, alignItems: 'center', paddingVertical: 12, borderRadius: 14, backgroundColor: c.bg2 },
  degree: { fontSize: 14, color: c.fg1 },
  hour: { fontSize: 12, color: c.fg2 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginVertical: 15 },
  chip: {
    borderRadius: 20,
    paddingVertical: 8,
    paddingHorizontal: 14,
    backgroundColor: c.accentGhost,
    borderWidth: 1,
    borderColor: c.accentDim,
  },
  pressed: { transform: [{ scale: 0.97 }] },
  chipText: { color: c.accentText, fontSize: 14, letterSpacing: 0.25, lineHeight: 21 },
  suggestion: {
    borderRadius: 17,
    backgroundColor: c.bg1,
    padding: 16,
    borderWidth: 1,
    borderColor: c.glassLine,
    flexDirection: 'row',
    gap: 14,
    alignItems: 'center',
  },
  title: { fontSize: 15, lineHeight: 22, fontWeight: '600', color: c.fg1 },
  description: { fontSize: 13, lineHeight: 19, marginTop: 3, color: c.fg2 },
})
