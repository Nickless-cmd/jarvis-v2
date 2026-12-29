import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  Animated,
  AppState,
  Easing,
  Keyboard,
  Linking,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { Camera, MapPin, Bell, Mic, X } from 'lucide-react-native'
import { useTheme, useStyles, type Theme } from '../theme/ThemeContext'
import { ActionRow, useMotion } from './CompanionStage'
import type { Tilladelse } from '../lib/onboarding'
import { alleredeGivneTilladelser, bedOmTilladelse } from '../lib/permissionRequests'

export function Sheet({
  title,
  close,
  children,
  back = close,
  ownScroll = false,
  eyebrow = 'Jarvis',
  shortcut,
}: {
  title: string
  /** Samtalepanelet har selv søgning, rulleliste og en fast knaprække. */
  shortcut?: { label: string; press: () => void }
  eyebrow?: string
  ownScroll?: boolean
  close: () => void
  children: ReactNode
  back?: () => void
}) {
  const ui = useSheetStyles()
  const { color } = useTheme()
  const { bottom } = useSafeAreaInsets()
  const motion = useMotion()
  const [enter] = useState(motion)
  const [y] = useState(() => new Animated.Value(enter ? 55 : 0))
  const opacity = useMemo(() => y.interpolate({ inputRange: [0, 55], outputRange: [1, 0] }), [y])
  useLayoutEffect(() => { Keyboard.dismiss() }, [])
  useLayoutEffect(() => {
    if (!enter || !motion) {
      y.setValue(0)
      return
    }
    const slide = Animated.timing(y, {
      toValue: 0, duration: 300, easing: Easing.out(Easing.cubic),
      useNativeDriver: true, isInteraction: false,
    })
    slide.start()
    return () => slide.stop()
  }, [enter, motion, y])
  const ref = useRef<ScrollView>(null)
  useEffect(() => {
    ref.current?.scrollTo({ y: 0, animated: false })
  }, [title])
  return (
    <Modal
      transparent
      statusBarTranslucent
      visible
      onRequestClose={back}
      animationType="none"
      hardwareAccelerated
    >
      <View style={{ flex: 1, justifyContent: 'flex-end' }}>
        <Pressable
          onPress={close}
          accessible={false}
          style={[StyleSheet.absoluteFill, { backgroundColor: '#0009' }]}
        />
        <Animated.View
          style={[
            ui.sheet,
            ownScroll && { height: '94%', paddingHorizontal: 0 },
            {
              opacity,
              transform: [{ translateY: y }],
              paddingBottom: ownScroll ? Math.max(22, bottom) : bottom + 22,
            },
          ]}
        >
          <View style={ui.grip} />
          {ownScroll ? (
            children
          ) : (
            <>
              <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
                <View style={{ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                  <Text style={{ color: color.accentText, fontSize: 13, fontWeight: '600' }}>{eyebrow}</Text>
                  {shortcut && (
                    <>
                      <Text style={{ color: color.accentText }}>·</Text>
                      <Pressable
                        style={{ flexShrink: 1, paddingVertical: 10 }}
                        hitSlop={6}
                        onPress={shortcut.press}
                        accessibilityRole="button"
                      >
                        <Text style={{ color: color.accentText, fontSize: 13 }}>{shortcut.label}</Text>
                      </Pressable>
                    </>
                  )}
                </View>
                <Pressable
                  accessibilityLabel="Luk"
                  accessibilityRole="button"
                  onPress={close}
                  hitSlop={6}
                  style={ui.close}
                >
                  <X size={21} color={color.fg1} />
                </Pressable>
              </View>
              <Text accessibilityRole="header" style={ui.h2}>
                {title}
              </Text>
              <ScrollView ref={ref} keyboardShouldPersistTaps="always" keyboardDismissMode="on-drag"
                removeClippedSubviews={false} showsVerticalScrollIndicator={false}>
                {children}
              </ScrollView>
            </>
          )}
        </Animated.View>
      </View>
    </Modal>
  )
}

export function Choice({
  title,
  action,
  secondary = false,
  disabled = false,
}: {
  title: string
  action: () => void
  secondary?: boolean
  disabled?: boolean
}) {
  const ui = useSheetStyles()
  const { color } = useTheme()
  return (
    <Pressable
      disabled={disabled}
      accessibilityRole="button"
      onPress={action}
      style={({ pressed }) => [
        ui.button,
        secondary && { backgroundColor: color.bg3 },
        (pressed || disabled) && { opacity: 0.64 },
      ]}
    >
      <Text style={{ fontWeight: '600', fontSize: 15, color: secondary ? color.fg1 : color.onAccent }}>
        {title}
      </Text>
    </Pressable>
  )
}

const kinds = {
  lokation: [
    MapPin,
    'Placering',
    'Vejret der, hvor du er',
    'Jeg kan hente vejret for dit område, når du spørger. En omtrentlig placering er nok. Du kan altid skrive byen selv.',
  ],
  push: [
    Bell,
    'Notifikationer',
    'Besked når en opgave er klar',
    'Jeg kan give dig besked, når en opgave er færdig. Du kan også bare åbne appen og se efter.',
  ],
  kamera: [
    Camera,
    'Kamera',
    'Vis mig, hvad du ser',
    'Du kan vise mig en fejl eller en ting, du har et spørgsmål til. Du kan også vælge et billede.',
  ],
  mikrofon: [
    Mic,
    'Mikrofon',
    'Tal i stedet for at skrive',
    'Brug stemmen til at diktere en besked. Du kan altid skrive i stedet.',
  ],
} as const

export function Access({
  close,
  first = false,
  initial,
  use,
  onPush,
  refusals,
  rememberRefusals,
  city,
  manualWeather,
}: {
  refusals?: Tilladelse[]
  rememberRefusals?: (value: Tilladelse[]) => void
  city?: string
  manualWeather?: () => void
  onPush?: () => void
  close: () => void
  first?: boolean
  initial?: Tilladelse
  use?: (k: Tilladelse) => void
}) {
  const ui = useSheetStyles()
  const [selected, select] = useState<Tilladelse | undefined>(initial)
  const [granted, set] = useState<Tilladelse[]>([])
  const [refused, remember] = useState<Tilladelse[]>(refusals ?? [])
  useEffect(() => {
    rememberRefusals?.(refused)
  }, [rememberRefusals, refused])
  const [view, change] = useState<'detail' | 'guide' | 'denied' | 'success'>('detail')
  const denied = selected && refused.includes(selected)
  const revision = useRef(0)
  const [busy, wait] = useState(false)
  const [problem, fail] = useState(false)
  const gate = useRef(false)
  useEffect(() => {
    let live = true
    const refresh = () => {
      if (gate.current) return
      const version = ++revision.current
      void alleredeGivneTilladelser()
        .then((v) => {
          if (!live || revision.current !== version) return
          set(v)
          remember((old) => old.filter((k) => !v.includes(k)))
        })
        .catch(() => {
          if (live && revision.current === version) fail(true)
        })
    }
    refresh()
    const sub = AppState.addEventListener('change', (s) => {
      if (s === 'active') refresh()
    })
    return () => {
      live = false
      sub.remove()
    }
  }, [])
  const reset = () => {
    if (gate.current) return
    select(undefined)
    change('detail')
    fail(false)
  }
  const ask = async () => {
    if (!selected || gate.current) return
    gate.current = true
    revision.current++
    wait(true)
    fail(false)
    try {
      const ok = await bedOmTilladelse(selected)
      remember((old) => (ok ? old.filter((k) => k !== selected) : [...new Set([...old, selected])]))
      change(ok ? 'success' : 'denied')
      if (ok && selected === 'push') onPush?.()
      if (ok) set((prev) => [...new Set([...prev, selected])])
    } catch {
      fail(true)
    } finally {
      gate.current = false
      wait(false)
    }
  }
  const ok = selected && granted.includes(selected)
  const guide = view === 'guide' && !ok
  const refusedNow = view === 'denied' && !ok
  const title = !selected
    ? first
      ? 'Hvad må jeg hjælpe med?'
      : 'Dine adgange'
    : guide
      ? 'Vi tager det sammen'
      : refusedNow
        ? 'Det er helt okay'
        : ok && view === 'success'
          ? kinds[selected][1] + ' er tilladt'
          : kinds[selected][1]
  const settings = () => void Linking.openSettings().catch(() => fail(true))
  return (
    <Sheet
      title={title}
      close={close}
      eyebrow={first && !selected ? 'Første opstart' : 'Jarvis'}
      back={guide ? () => change('detail') : selected ? reset : close}
    >
      {!selected ? (
        <>
          <Text style={ui.body}>
            {first
              ? 'Vælg det, du vil prøve. Du kan springe alt over og spørge mig senere.'
              : 'Tryk for at se hvorfor, få hjælp eller ændre dit valg.'}
          </Text>
          {(Object.keys(kinds) as Tilladelse[]).map((k, i) => (
            <ActionRow
              key={k}
              divider={i > 0}
              icon={kinds[k][0]}
              title={kinds[k][1]}
              detail={
                granted.includes(k)
                  ? 'Tilladt · ændr valg'
                  : refused.includes(k)
                    ? 'Afvist · få hjælp'
                    : kinds[k][2]
              }
              action={() => {
                change('detail')
                select(k)
              }}
            />
          ))}
          <Choice title={first ? 'Fortsæt til Jarvis' : 'Færdig'} action={close} />
          {first && (
            <Pressable accessibilityRole="button" onPress={close}>
              <Text style={ui.link}>Spørg mig først, når jeg får brug for det</Text>
            </Pressable>
          )}
          <Text style={ui.note}>Du kan altid ændre dine valg i telefonens indstillinger.</Text>
        </>
      ) : (
        <>
          {guide ? (
            <>
              <Text style={ui.body}>
                Hvis telefonen ikke spørger igen, kan du typisk gøre sådan på Android.
              </Text>
              {[
                'Hold fingeren på Jarvis-ikonet.',
                'Tryk på ⓘ Appinfo.',
                'Vælg ' +
                  (selected === 'push' ? 'Notifikationer' : 'Tilladelser → ' + kinds[selected][1]) +
                  ' og tillad adgang.',
                'Gå tilbage til Jarvis.',
              ].map((step, i) => (
                <Text key={i} style={ui.body}>
                  {i + 1}. {step}
                </Text>
              ))}
              <Choice title="Åbn Android-indstillinger" action={settings} />
              <Pressable accessibilityRole="button" onPress={close}>
                <Text style={ui.link}>Lad det være som nu</Text>
              </Pressable>
            </>
          ) : refusedNow ? (
            <>
              <Text style={ui.body}>
                Du kan altid skrive “hjælp med {kinds[selected][1].toLowerCase()}” i chatten eller trykke på
                Adgange.
              </Text>
              {selected === 'lokation' && manualWeather ? (
                <Choice
                  title={city ? 'Brug ' + city + ' i stedet' : 'Skriv byen i stedet'}
                  action={manualWeather}
                />
              ) : (
                <Choice title="Fortsæt uden" action={close} />
              )}
              <Choice secondary title="Hjælp mig med at ændre det" action={() => change('guide')} />
            </>
          ) : (
            <>
              <Text style={ui.body}>{kinds[selected][3]}</Text>
              {ok ? (
                <>
                  {use && selected !== 'push' && (
                    <Choice title="Prøv funktionen" action={() => use(selected)} />
                  )}
                  {selected === 'push' && (
                    <Text style={ui.note}>
                      Når en opgave er færdig, kan Jarvis give dig besked her på telefonen.
                    </Text>
                  )}
                  <Choice secondary title="Ændr adgang på telefonen" action={settings} />
                </>
              ) : (
                <>
                  {denied && (
                    <>
                      <Text style={ui.note}>
                        Du sagde nej tidligere. Det er helt i orden. Jeg kan vise dig, hvordan du ændrer det.
                      </Text>
                      <Choice title="Vis mig hvordan" action={() => change('guide')} />
                    </>
                  )}
                  <Choice
                    disabled={busy}
                    secondary={!!denied}
                    title={denied ? 'Prøv at spørge igen' : 'Anmod om adgang'}
                    action={() => void ask()}
                  />
                </>
              )}
            </>
          )}
          {!refusedNow && !guide && (
            <Pressable
              disabled={busy}
              accessibilityRole="button"
              onPress={selected === 'lokation' && manualWeather ? manualWeather : close}
            >
              <Text style={ui.link}>
                {selected === 'lokation' && manualWeather
                  ? city
                    ? 'Brug ' + city + ' uden placering'
                    : 'Skriv byen uden placering'
                  : 'Fortsæt uden'}
              </Text>
            </Pressable>
          )}
          <Pressable disabled={busy} accessibilityRole="button" onPress={reset}>
            <Text style={ui.link}>Alle adgange</Text>
          </Pressable>
        </>
      )}
      {problem && (
        <Text accessibilityRole="alert" style={ui.body}>
          Tjek adgangen i telefonens indstillinger.
        </Text>
      )}
    </Sheet>
  )
}

export const useSheetStyles = () => useStyles(sheetStyles)
const sheetStyles = ({ color: c }: Theme) => StyleSheet.create({
  sheet: {
    backgroundColor: c.bg1,
    borderTopLeftRadius: 28,
    borderTopRightRadius: 28,
    paddingHorizontal: 22,
    maxHeight: '94%',
    paddingTop: 11,
  },
  grip: {
    alignSelf: 'center',
    height: 4,
    width: 40,
    borderRadius: 4,
    backgroundColor: c.fg3,
    marginBottom: 16,
  },
  close: {
    borderRadius: 20,
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: c.glassFill,
    borderColor: c.glassLine,
    borderWidth: 1,
  },
  h2: {
    fontSize: 22,
    fontWeight: '600',
    letterSpacing: -0.6,
    color: c.fg1,
    lineHeight: 29,
    marginVertical: 10,
  },
  body: { fontSize: 15, lineHeight: 23, color: c.fg2, marginVertical: 10 },
  note: {
    fontSize: 13,
    lineHeight: 19,
    color: c.fg2,
    backgroundColor: c.glassFill,
    padding: 13,
    borderRadius: 14,
    marginVertical: 14,
  },
  link: { fontSize: 14, lineHeight: 21, color: c.accentText, paddingVertical: 12, textAlign: 'center' },
  button: {
    backgroundColor: c.accent,
    borderRadius: 17,
    minHeight: 48,
    justifyContent: 'center',
    paddingHorizontal: 16,
    paddingVertical: 10,
    alignItems: 'center',
    marginTop: 12,
  },
})
