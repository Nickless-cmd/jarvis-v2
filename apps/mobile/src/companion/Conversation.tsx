import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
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
import { Cloud, CloudRain, CloudSnow, Sun, ArrowUpRight } from 'lucide-react-native'
import type { ChatMessage } from '../lib/types'
import type { Tilladelse } from '../lib/onboarding'
import { degrees, type Forecast } from './weather'
import { useReducedMotion } from '../lib/useReducedMotion'
import { WeatherCard } from './CompanionStage'

type Topic = 'weather' | 'access' | Tilladelse
type Controls = {
  weather?: Forecast | null
  answerId?: string
  weatherId?: string
  topic?: Topic
  code: boolean
  busy: boolean
  choose: (action: Topic) => void
  chat: () => void
}
export const ConversationContext = createContext<Controls | null>(null)

// Only the user's latest question can suggest an access shortcut. It can
// open an explanation, never trigger the OS prompt, send or share data.
export function latestQuestion(messages: ChatMessage[]): Topic | undefined {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i]!
    if (m.role !== 'user') continue
    const text = String(m.content || '').slice(0, 512)
    if (/lokation|placering|\bgps\b|hvor er jeg/i.test(text)) return 'lokation'
    if (/mikrofon|dikter/i.test(text)) return 'mikrofon'
    if (/kamera/i.test(text)) return 'kamera'
    if (/notifikation/i.test(text)) return 'push'
    if (/tilladelse|adgange|hjælp med adgang/i.test(text)) return 'access'
    if (/vejr|regn|temperatur|vindstyrke/i.test(text)) return 'weather'
    return undefined
  }
  return undefined
}

function Appear({ delay, children, cell = false }: { delay: number; children: ReactNode; cell?: boolean }) {
  const motion = !useReducedMotion()
  const alpha = useRef(new Animated.Value(0)).current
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

export function Hours({ weather }: { weather: Forecast }) {
  if (!weather.hours.length) return null
  return (
    <View style={s.hours}>
      {weather.hours.map((h, i) => {
        const Icon = /regn|rain|byger|drizzle/i.test(h.description)
          ? CloudRain
          : /sne|snow/i.test(h.description)
            ? CloudSnow
            : /sol|klar|clear/i.test(h.description)
              ? Sun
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
          </Appear>
        )
      })}
    </View>
  )
}

function Chip({ title, press }: { title: string; press: () => void }) {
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
  const ctx = useContext(ConversationContext)
  const { height, width } = useWindowDimensions()
  const [hidden, hide] = useState<string>()
  if (!ctx) return <>{children}</>
  const weather = !ctx.code && ctx.weatherId === id ? ctx.weather : null
  const topic = ctx.topic
  const shortcuts = ctx.answerId === id && !ctx.busy && hidden !== id
  const horizontal = { marginHorizontal: Math.max(17, Math.min(26, width * 0.055)) }
  if (!weather && !(shortcuts && (ctx.code || topic))) return <>{children}</>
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
      {shortcuts && (ctx.code || topic || weather) && (
        <View style={horizontal}>
          <Appear delay={weather ? 350 : 0}>
            <View style={s.chips}>
              {ctx.code ? (
                <Chip title="Til Chat" press={ctx.chat} />
              ) : weather || topic === 'weather' ? (
                <>
                  <Chip title="Brug min placering" press={() => ctx.choose('lokation')} />
                  <Chip title="Vælg by" press={() => ctx.choose('weather')} />
                </>
              ) : topic ? (
                <>
                  <Chip title="Hjælp mig" press={() => ctx.choose(topic)} />
                  <Chip title="Måske senere" press={() => hide(id)} />
                </>
              ) : null}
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
  const { width } = useWindowDimensions()
  return (
    <ScrollView
      testID="start-suggestions"
      keyboardShouldPersistTaps="handled"
      style={[StyleSheet.absoluteFill, { bottom }]}
      contentContainerStyle={{
        paddingTop: 52,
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
          <ArrowUpRight size={17} color="#8ce5cd" />
        </Pressable>
      ))}
    </ScrollView>
  )
}

const s = StyleSheet.create({
  hours: { flexDirection: 'row', gap: 6, marginTop: 7, marginBottom: 14 },
  cell: { flex: 1, alignItems: 'center', paddingVertical: 12, borderRadius: 14, backgroundColor: '#1a2529' },
  degree: { fontSize: 14, color: '#f2f6f5' },
  hour: { fontSize: 12, color: '#a6baba' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginVertical: 15 },
  chip: {
    borderRadius: 20,
    paddingVertical: 8,
    paddingHorizontal: 14,
    backgroundColor: '#152a28',
    borderWidth: 1,
    borderColor: '#2a4842',
  },
  pressed: { transform: [{ scale: 0.97 }] },
  chipText: { color: '#b2e8d9', fontSize: 14, lineHeight: 21 },
  suggestion: {
    borderRadius: 17,
    backgroundColor: '#192222',
    padding: 16,
    borderWidth: 1,
    borderColor: '#ffffff12',
    flexDirection: 'row',
    gap: 14,
    alignItems: 'center',
  },
  title: { fontSize: 15, lineHeight: 22, fontWeight: '600', color: '#f2f6f5' },
  description: { fontSize: 13, lineHeight: 19, marginTop: 3, color: '#a5b2b1' },
})
