import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AppState,
  Image,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type GestureResponderEvent,
  type LayoutChangeEvent,
} from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { ArrowLeft, ArrowRight, Plus, RotateCw, X } from 'lucide-react-native'
import {
  displayAddress,
  previewSize,
  openBrowserStream,
  STANDARD_FRAME_MAAL,
  tilSideKoord,
  type BrowserStatus,
  type BrowserStream,
  type FrameMaal,
  type StreamFane,
} from '../lib/browserStream'
import { useAuthOptional } from '../state/AuthContext'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'

/**
 * Den delte browser på mobilen — Jarvis' server-side browser som
 * JPEG-frames over `/ws/browser`, samme kontrakt som PWA'en (desk bruger
 * en ægte WebContentsView i Electron). Se lib/browserStream.ts.
 *
 * Forstørrelsen er lokal, så telefonen ikke ændrer den delte browsers mål.
 *
 * Owner-only håndhæves af serveren. Lukker den med 1008, siger panelet
 * det i stedet for at stå tomt og lade som om.
 */
export function BrowserPanel({ aaben, onClose }: { aaben: boolean; onClose: () => void }) {
  const { config } = useAuthOptional()
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const insets = useSafeAreaInsets()
  const address = useRef<TextInput>(null)
  const [foreground, setForeground] = useState(AppState.currentState === 'active')
  const [invalid, setInvalid] = useState(false)
  const [zoom, setZoom] = useState(false)
  const [space, setSpace] = useState({ width: 0, height: 0 })
  useEffect(() => {
    const sub = AppState.addEventListener('change', state => setForeground(state === 'active'))
    return () => sub.remove()
  }, [])
  const [status, setStatus] = useState<BrowserStatus>('forbinder')
  const [lukkeKode, setLukkeKode] = useState<number | undefined>(undefined)
  const [frame, setFrame] = useState<string | null>(null)
  const [faner, setFaner] = useState<StreamFane[]>([])
  const [urlTekst, setUrlTekst] = useState('')
  const [skrivTekst, setSkrivTekst] = useState('')
  const [genforbind, setGenforbind] = useState(0)
  const strom = useRef<BrowserStream | null>(null)
  const maal = useRef({ width: 0, height: 0 })
  // Framens sande pixelmål (serverens fælles viewport, 1280×720), læst af
  // hver frame. Tryk skaleres hertil — visningens mål er kun nævneren.
  const frameMaal = useRef<FrameMaal>(STANDARD_FRAME_MAAL)
  const trykStart = useRef<{ x: number; y: number; rullet: boolean } | null>(null)
  const sidsteY = useRef(0)

  const aktiv = faner.find((f) => f.aktiv)

  useEffect(() => {
    setFrame(null)
    setFaner([])
    trykStart.current = null
    if (!aaben || !config || !foreground) return
    setStatus('forbinder')
    setLukkeKode(undefined)
    // Kun DENNE strøm må tale. Ved genforbindelse/config-skift kører
    // cleanup for den gamle, før den nye åbnes; en sen callback fra den
    // gamle socket (lukket-status, en frame, en faneliste) skal afvises,
    // ikke overskrive den nye forbindelses tilstand. browserStream
    // afviser selv efter close() — vagten her dækker også callbacks der
    // nåede at blive køet, før cleanup kørte.
    let aktiv = true
    const s = openBrowserStream(config, {
      onFrame: (uri, fMaal) => {
        if (!aktiv) return
        frameMaal.current = fMaal
        setFrame(uri)
      },
      onTabs: (f) => {
        if (aktiv) setFaner(f)
      },
      onStatus: (st, kode) => {
        if (!aktiv) return
        setStatus(st)
        if (st === 'lukket' || st === 'fejl') {
          setLukkeKode(kode)
          setFrame(null)
          setFaner([])
          trykStart.current = null
        }
      },
    })
    strom.current = s
    return () => {
      aktiv = false
      s.close()
      if (strom.current === s) strom.current = null
    }
  }, [aaben, config, genforbind, foreground])

  useEffect(() => {
    setUrlTekst('')
    setSkrivTekst('')
    setInvalid(false)
    setZoom(false)
  }, [aaben, config])

  const blank = aktiv?.url === 'about:blank'
  const connected = status === 'aaben' && foreground
  const size = previewSize(space, frameMaal.current, zoom)
  const canZoom = previewSize(space, frameMaal.current, true).width > space.width
  const version = aktiv?.tabsVersion

  const send = useCallback((msg: Parameters<BrowserStream['send']>[0]) => {
    if (!connected) return
    strom.current?.send(version && (msg.t === 'nav' || msg.t === 'tab') ? { ...msg, tabsVersion: version } : msg)
  }, [connected, version])

  const paaLayout = (e: LayoutChangeEvent) => {
    const { width, height } = e.nativeEvent.layout
    maal.current = { width, height }
    // Ingen `resize` til serveren: viewporten er den DELTE browsers
    // (1280×720 for alle klienter). At krympe den til telefonens mål
    // ville ændre siden for ejeren og enhver anden klient — og det var
    // den antagelse («frame og visning er samme rum»), der fik tryk til
    // at lande forkert. Tryk skaleres fra den synlige ramme.
  }

  const koord = (e: GestureResponderEvent) =>
    tilSideKoord(
      e.nativeEvent.locationX,
      e.nativeEvent.locationY,
      maal.current,
      // Framens sande mål, ikke visningens: midten af en 400×600-visning
      // af en 1280×720-frame er (640, 360) i siden.
      frameMaal.current,
    )

  const paaTrykStart = (e: GestureResponderEvent) => {
    trykStart.current = {
      x: e.nativeEvent.locationX,
      y: e.nativeEvent.locationY,
      rullet: false,
    }
    sidsteY.current = e.nativeEvent.locationY
  }

  const paaTrykFlyt = (e: GestureResponderEvent) => {
    const start = trykStart.current
    if (!start) return
    if (Math.abs(e.nativeEvent.locationX - start.x) > 10) start.rullet = true
    const dy = sidsteY.current - e.nativeEvent.locationY
    sidsteY.current = e.nativeEvent.locationY
    if (Math.abs(e.nativeEvent.locationY - start.y) > 12) start.rullet = true
    if (start.rullet && dy !== 0) {
      const { x, y } = koord(e)
      // Samme skalering som tryk: fingerens dp i visningen er frame-pixels
      // i siden, så rul følger indholdet under fingeren.
      const skala =
        maal.current.height > 0 ? frameMaal.current.height / maal.current.height : 1
      send({ t: 'mouse', kind: 'wheel', x, y, dy: Math.round(dy * skala) })
    }
  }

  const paaTrykSlut = (e: GestureResponderEvent) => {
    const start = trykStart.current
    trykStart.current = null
    if (!start || start.rullet) return
    const { x, y } = koord(e)
    send({ t: 'mouse', kind: 'down', x, y })
    send({ t: 'mouse', kind: 'up', x, y })
  }

  const statusTekst =
    status === 'aaben'
      ? blank ? 'Delt browser' : aktiv?.titel || aktiv?.url || 'Forbundet'
      : status === 'forbinder'
        ? 'Forbinder til Jarvis’ browser…'
        : lukkeKode === 1008
          ? 'Den delte browser er kun for ejeren — serveren lukkede forbindelsen.'
          : 'Forbindelsen til browseren er lukket.'

  return (
    <Modal visible={aaben} animationType="slide" onRequestClose={onClose}>
      <View style={[styles.root, { paddingTop: insets.top, paddingBottom: insets.bottom }]}>
        <View style={styles.bar}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Tilbage"
            hitSlop={8}
            onPress={() => send({ t: 'nav', action: 'back' })}
            style={styles.knap}
          >
            <ArrowLeft size={19} color={tokens.color.fg2} strokeWidth={1.9} />
          </Pressable>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Frem"
            hitSlop={8}
            onPress={() => send({ t: 'nav', action: 'forward' })}
            style={styles.knap}
          >
            <ArrowRight size={19} color={tokens.color.fg2} strokeWidth={1.9} />
          </Pressable>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Genindlæs"
            hitSlop={8}
            onPress={() => send({ t: 'nav', action: 'reload' })}
            style={styles.knap}
          >
            <RotateCw size={17} color={tokens.color.fg2} strokeWidth={1.9} />
          </Pressable>
          <TextInput
            ref={address}
            accessibilityLabel="Webadresse"
            editable={connected}
            style={styles.url}
            value={urlTekst}
            onChangeText={value => { setUrlTekst(value); setInvalid(false) }}
            placeholder={blank ? 'Webadresse' : aktiv?.url || 'Adresse'}
            placeholderTextColor={tokens.color.fg3}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
            returnKeyType="go"
            onSubmitEditing={() => {
              const url = displayAddress(urlTekst)
              if (!url) { setInvalid(true); return }
              send({ t: 'nav', action: 'goto', url })
              setUrlTekst('')
            }}
          />
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Luk browseren"
            hitSlop={8}
            onPress={onClose}
            style={styles.knap}
          >
            <X size={20} color={tokens.color.fg2} strokeWidth={1.9} />
          </Pressable>
        </View>

        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.faner}>
          {faner.map((f) => (
            <Pressable
              key={f.id}
              accessibilityRole="button"
              accessibilityLabel={`Fane: ${f.titel || f.url}`}
              onPress={() => send({ t: 'tab', action: 'switch', index: f.id })}
              style={[styles.fane, f.aktiv && styles.faneAktiv]}
            >
              <Text style={styles.faneTekst} numberOfLines={1}>
                {f.url === 'about:blank' ? 'Ny fane' : f.titel || f.url || 'Ny fane'}
              </Text>
            </Pressable>
          ))}
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Ny fane"
            onPress={() => send({ t: 'tab', action: 'new' })}
            style={styles.fane}
          >
            <Plus size={15} color={tokens.color.fg2} strokeWidth={2} />
          </Pressable>
        </ScrollView>

        <Text style={styles.status} numberOfLines={1} testID="browser-status">
          {invalid ? 'Angiv en webadresse, fx eksempel.dk' : statusTekst}
        </Text>

        <View style={styles.flade} onLayout={e => {
          const {width, height} = e.nativeEvent.layout
          setSpace({width, height})
        }}>
          {connected && blank ? (
            <View style={styles.tom}>
              <Text style={styles.tomTekst}>Åbn en side her, og følg med, når Jarvis bruger den delte browser.</Text>
              <Pressable accessibilityRole="button" onPress={() => address.current?.focus()} style={styles.genforbind}>
                <Text style={styles.genforbindTekst}>Skriv webadresse</Text>
              </Pressable>
            </View>
          ) : connected && frame ? (
            <ScrollView horizontal key={String(zoom)} scrollEnabled={zoom}
              contentContainerStyle={{ flexGrow: 1, alignItems: 'center', justifyContent: 'center' }}>
              <View style={size} onLayout={paaLayout} onTouchStart={paaTrykStart}
                onTouchMove={paaTrykFlyt} onTouchEnd={paaTrykSlut} onTouchCancel={() => { trykStart.current = null }}>
                <Image source={{ uri: frame }} style={styles.frame} resizeMode="contain"
                  accessibilityLabel="Jarvis’ browser" fadeDuration={0} />
              </View>
            </ScrollView>
          ) : (
            <View style={styles.tom}>
              <Text style={styles.tomTekst}>
              {status === 'lukket' || status === 'fejl'
                  ? statusTekst
                  : 'Venter på første billede fra browseren…'}
              </Text>
              {status === 'lukket' || status === 'fejl' ? (
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel="Forbind igen"
                  onPress={() => setGenforbind((n) => n + 1)}
                  style={styles.genforbind}
                >
                  <Text style={styles.genforbindTekst}>Forbind igen</Text>
                </Pressable>
              ) : null}
            </View>
          )}
        </View>

        {connected && !blank && frame && canZoom ? (
          <Pressable accessibilityRole="button" onPress={() => setZoom(v => !v)} style={styles.genforbind}>
            <Text style={styles.genforbindTekst}>{zoom ? 'Vis hele siden' : 'Forstør siden'}</Text>
          </Pressable>
        ) : null}
        {connected && !blank && frame ? <View style={styles.skrivBar}>
          <TextInput
            accessibilityLabel="Skriv i siden"
            style={styles.skriv}
            value={skrivTekst}
            onChangeText={setSkrivTekst}
            placeholder="Skriv i siden (tryk på feltet først)"
            placeholderTextColor={tokens.color.fg3}
            returnKeyType="send"
            onSubmitEditing={() => {
              if (!skrivTekst) return
              send({ t: 'text', text: skrivTekst })
              send({ t: 'key', kind: 'down', key: 'Enter' })
              send({ t: 'key', kind: 'up', key: 'Enter' })
              setSkrivTekst('')
            }}
          />
        </View> : null}
      </View>
    </Modal>
  )
}

const makestyles = (tokens: Theme) =>
  StyleSheet.create({
    root: { flex: 1, backgroundColor: tokens.color.bg0 },
    bar: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 2,
      paddingHorizontal: tokens.spacing.sm,
      paddingVertical: tokens.spacing.sm,
    },
    knap: { padding: 6 },
    url: {
      flex: 1,
      color: tokens.color.fg1,
      backgroundColor: tokens.color.bg2,
      borderRadius: tokens.radius.md,
      paddingHorizontal: tokens.spacing.md,
      paddingVertical: 8,
      fontSize: 14,
    },
    faner: { flexGrow: 0, paddingHorizontal: tokens.spacing.sm },
    fane: {
      backgroundColor: tokens.color.bg2,
      borderRadius: tokens.radius.md,
      paddingHorizontal: tokens.spacing.md,
      paddingVertical: 6,
      marginRight: 6,
      maxWidth: 180,
      justifyContent: 'center',
    },
    faneAktiv: { backgroundColor: tokens.color.bg3 },
    faneTekst: { color: tokens.color.fg2, fontSize: 13 },
    status: {
      color: tokens.color.fg3,
      fontSize: 12,
      paddingHorizontal: tokens.spacing.md,
      paddingVertical: 4,
    },
    flade: { flex: 1, backgroundColor: tokens.color.bg1 },
    frame: { width: '100%', height: '100%' },
    tom: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: tokens.spacing.xl, gap: tokens.spacing.md },
    tomTekst: { color: tokens.color.fg2, fontSize: 15, textAlign: 'center', lineHeight: 22 },
    genforbind: {
      backgroundColor: tokens.color.bg2,
      borderRadius: tokens.radius.md,
      paddingHorizontal: tokens.spacing.lg,
      paddingVertical: 10,
    },
    genforbindTekst: { color: tokens.color.fg1, fontSize: 15, fontWeight: '600' },
    skrivBar: { padding: tokens.spacing.sm },
    skriv: {
      color: tokens.color.fg1,
      backgroundColor: tokens.color.bg2,
      borderRadius: tokens.radius.md,
      paddingHorizontal: tokens.spacing.md,
      paddingVertical: 10,
      fontSize: 15,
    },
  })
