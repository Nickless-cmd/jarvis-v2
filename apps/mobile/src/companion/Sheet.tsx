import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  AccessibilityInfo,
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
import { ActionRow, mint } from './CompanionStage'
import type { Tilladelse } from '../lib/onboarding'
import { alleredeGivneTilladelser, bedOmTilladelse } from '../lib/permissionRequests'

export function Sheet({
  title,
  close,
  children,
  back = close,
  ownScroll = false,
}: {
  title: string
  /** Samtalepanelet har selv søgning, rulleliste og en fast knaprække. */
  ownScroll?: boolean
  close: () => void
  children: ReactNode
  back?: () => void
}) {
  const { bottom } = useSafeAreaInsets()
  const visible = useRef(true)
  useEffect(() => {
    visible.current = true
    return () => {
      visible.current = false
    }
  }, [])
  const y = useRef(new Animated.Value(55)).current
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
      onShow={() => {
        Keyboard.dismiss()
        void AccessibilityInfo.isReduceMotionEnabled()
          .catch(() => true)
          .then((reduced) => {
            if (!visible.current) return
            Animated.timing(y, {
              toValue: 0,
              duration: reduced ? 0 : 300,
              easing: Easing.out(Easing.cubic),
              useNativeDriver: true,
            }).start()
          })
      }}
    >
      <View style={{ flex: 1, justifyContent: 'flex-end' }}>
        <Pressable
          onPress={close}
          accessible={false}
          style={[StyleSheet.absoluteFill, { backgroundColor: '#010607a8' }]}
        />
        <Animated.View
          style={[ui.sheet, ownScroll && { height: '94%', paddingHorizontal: 0 }, { transform: [{ translateY: y }], paddingBottom: Math.max(22, bottom) }]}
        >
          <View style={ui.grip} />
          {ownScroll ? children : <>
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
            <Text style={{ color: mint, fontSize: 13, fontWeight: '600' }}>Jarvis</Text>
            <Pressable accessibilityLabel="Luk" accessibilityRole="button" onPress={close} style={ui.close}>
              <X size={21} color="#f2f6f5" />
            </Pressable>
          </View>
          <Text accessibilityRole="header" style={ui.h2}>
            {title}
          </Text>
          <ScrollView ref={ref} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
            {children}
          </ScrollView>
          </>}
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
  return (
    <Pressable
      disabled={disabled}
      accessibilityRole="button"
      onPress={action}
      style={({ pressed }) => [
        ui.button,
        secondary && { backgroundColor: '#273333' },
        (pressed || disabled) && { opacity: 0.64 },
      ]}
    >
      <Text style={{ fontWeight: '600', fontSize: 15, color: secondary ? '#dceae7' : '#102521' }}>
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
    'En omtrentlig placering er nok. Du kan altid skrive byen selv.',
  ],
  push: [
    Bell,
    'Notifikationer',
    'Besked når en opgave er klar',
    'Du kan også selv åbne appen og se aktiviteten.',
  ],
  kamera: [
    Camera,
    'Kamera',
    'Vis mig noget',
    'Du kan vise mig en fejl eller en ting, du har et spørgsmål til. Du kan også vælge et billede.',
  ],
  mikrofon: [
    Mic,
    'Mikrofon',
    'Tal med mig',
    'Brug stemmen til at diktere en besked. Du kan altid skrive i stedet.',
  ],
} as const

export function Access({
  close,
  first = false,
  initial,
  use,
  onPush,
}: {
  onPush?: () => void
  close: () => void
  first?: boolean
  initial?: Tilladelse
  use?: (k: Tilladelse) => void
}) {
  const [selected, select] = useState<Tilladelse | undefined>(initial)
  const [granted, set] = useState<Tilladelse[]>([])
  const [denied, deny] = useState(false)
  const [busy, wait] = useState(false)
  const [problem, fail] = useState(false)
  const gate = useRef(false)
  useEffect(() => {
    let live = true
    const refresh = () =>
      void alleredeGivneTilladelser()
        .then((v) => {
          if (live) set(v)
        })
        .catch(() => {
          if (live) fail(true)
        })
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
    select(undefined)
    deny(false)
    fail(false)
  }
  const ask = async () => {
    if (!selected || gate.current) return
    gate.current = true
    wait(true)
    try {
      const ok = await bedOmTilladelse(selected)
      deny(!ok)
      if (ok && selected === 'push') onPush?.()
      if (ok) set((prev) => [...new Set([...prev, selected])])
    } finally {
      gate.current = false
      wait(false)
    }
  }
  const ok = selected && granted.includes(selected)
  return (
    <Sheet
      title={selected ? kinds[selected][1] : first ? 'Hvad må jeg hjælpe med?' : 'Dine adgange'}
      close={close}
      back={selected ? reset : close}
    >
      {selected ? (
        <View>
          <Text style={ui.body}>
            {kinds[selected][2]}. {kinds[selected][3]}
          </Text>
          {ok ? (
            <>
              <Text style={ui.body}>Tilladt på telefonen.</Text>
              {use && selected !== 'push' && <Choice title="Brug funktionen" action={() => use(selected)} />}
            </>
          ) : (
            <Choice
              disabled={busy}
              title={denied ? 'Prøv at spørge igen' : 'Anmod om adgang'}
              action={() => void ask()}
            />
          )}
          {denied && (
            <Text style={ui.body}>
              Det er helt okay at sige nej. Viser Android ikke spørgsmålet igen, kan du åbne Appinfo og vælge{' '}
              {selected === 'push' ? 'Notifikationer' : 'Tilladelser → ' + kinds[selected][1]}. Vend tilbage
              hertil bagefter.
            </Text>
          )}
          <Choice
            secondary
            title="Åbn Android-indstillinger"
            action={() => void Linking.openSettings().catch(() => fail(true))}
          />
          <Choice secondary title="Alle adgange" action={reset} />
        </View>
      ) : (
        <>
          <Text style={ui.body}>
            {first
              ? 'Vælg det, du vil prøve. Du kan springe alt over og spørge mig senere.'
              : 'Tryk for at se hvorfor, få hjælp eller ændre dit valg.'}
          </Text>
          {(Object.keys(kinds) as Tilladelse[]).map((k) => (
            <ActionRow
              key={k}
              icon={kinds[k][0]}
              title={kinds[k][1]}
              detail={granted.includes(k) ? 'Tilladt på telefonen' : kinds[k][2]}
              action={() => select(k)}
            />
          ))}
        </>
      )}
      {problem && (
        <Text accessibilityRole="alert" style={ui.body}>
          Kunne ikke åbne telefonens indstillinger.
        </Text>
      )}
      <Choice
        secondary
        title={first ? 'Spring over' : selected ? 'Fortsæt uden ændringer' : 'Færdig'}
        action={close}
      />
    </Sheet>
  )
}

export const ui = StyleSheet.create({
  sheet: {
    backgroundColor: '#171e1f',
    borderTopLeftRadius: 28,
    borderTopRightRadius: 28,
    paddingHorizontal: 22,
    maxHeight: '94%',
    paddingTop: 10,
  },
  grip: {
    alignSelf: 'center',
    height: 4,
    width: 40,
    borderRadius: 4,
    backgroundColor: '#53615f',
    marginBottom: 8,
  },
  close: {
    borderRadius: 20,
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#ffffff08',
    borderColor: '#ffffff15',
    borderWidth: 1,
  },
  h2: {
    fontSize: 22,
    fontWeight: '600',
    letterSpacing: -0.6,
    color: '#f2f6f5',
    marginTop: 8,
    marginBottom: 12,
  },
  body: { fontSize: 15, lineHeight: 23, color: '#b9c9c6', marginVertical: 8 },
  button: {
    backgroundColor: '#81e7c7',
    borderRadius: 24,
    minHeight: 48,
    justifyContent: 'center',
    paddingHorizontal: 16,
    paddingVertical: 10,
    alignItems: 'center',
    marginTop: 12,
  },
})
