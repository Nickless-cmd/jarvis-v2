import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { ActivityIndicator, Linking, Modal, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { QrScanScreen } from './QrScanScreen'
import { DataControlsScreen } from './DataControlsScreen'
import { MemoryScreen } from './MemoryScreen'
import { SensorPrivacyScreen } from './SensorPrivacyScreen'
import { apiFetch,
  getAccountMe,
  googleLinkStart,
  googleLoginResult,
  getPresenceDebug,
  health,
  listConnectors,
  setConnectorEnabled,
  type GoogleLoginResult
} from '../lib/apiClient'
import type { AccountProfile, Connector } from '../lib/types'
import { useAuth } from '../state/AuthContext'
import { useConnectivity } from '../lib/useConnectivity'
import { tokens } from '../theme/tokens'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { bubble } from '../lib/bubbleModule'
import { loadBubblePersist, saveBubblePersist } from '../lib/bubbleSetting'
import { loadPrecision, precisionLabel, savePrecision, type LocationPrecision } from '../lib/location'
import { loadBatterySaver, saveBatterySaver } from '../lib/batteryPrefs'
import { loadFullThinking, saveFullThinking } from '../lib/fullThinking'
import { loadCameraPrefs } from '../lib/cameraPrefs'
import { getOrCreateDeviceIdentity } from '../lib/deviceIdentity'
import { sensorRowsFromState } from '../lib/sensorPrivacy'
import { summarizeDevices, type DevicePresenceRow } from '../lib/devicePresenceView'
import { buildSettingsHealthTiles } from '../lib/settingsHealth'
import { loadOutbox } from '../lib/offlineOutbox'
import { NotificationsSection } from '../components/NotificationsSection'
import { AppearanceSection } from '../components/AppearanceSection'
import { LanguageSection } from '../components/LanguageSection'
import { SvarstilSection } from '../components/SvarstilSection'
import { useI18n } from '../i18n/I18nContext'
import { SETTINGS_GRUPPER, matcherSoegning, settingsVaerdier, type SettingsPunktId } from '../lib/settingsGrupper'
import { SettingsGruppeKort, SettingsKontoRaekke, SettingsRaekke } from '../components/SettingsRaekke'
import { SettingsDetalje } from '../components/SettingsDetalje'
import { SVARSTILE, hentSvarstil, type Svarstil } from '../lib/svarstil'

const CONN_LABEL: Record<string, string> = {
  connected: 'Forbundet til Jarvis ✓',
  reconnecting: 'Genopretter forbindelse…',
  offline: 'Offline'
}

const GOOGLE_LINK_POLL_ATTEMPTS = 75
const GOOGLE_LINK_POLL_MS = 2000

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

/** Fuld Settings-skærm (Claude-parity): konto · plugins/connectors · Google ·
 *  diagnostik · log ud. Plugins bor HER — ikke i hovedpanelet (spec §"Settings
 *  vs Plugins"). Vises som fuldskærms-modal fra panelets tandhjul. */
/** «Bjørn Slot» → «BS». Tom/ukendt → «?» frem for en tom cirkel. */
export function initials(name: string): string {
  const parts = String(name || '').trim().split(/[\s@._-]+/).filter(Boolean)
  if (!parts.length) return '?'
  const first = parts[0]![0] ?? ''
  const last = parts.length > 1 ? (parts[parts.length - 1]![0] ?? '') : ''
  return (first + last).toUpperCase() || '?'
}

/** De gamle sektions-navne. De er ikke laengere raekker i listen — flere af
 *  dem er nu fragmenter der saettes sammen bag ÉN raekke (fx `enheder` +
 *  `forbind`, og hele `Avanceret`). */
/** Rudens overskrift. Samme ord som paa raekken, saa man ved hvor man landede. */
const DETALJE_TITEL: Record<string, string> = {
  udseende: 'Udseende', sprog: 'Sprog', svarstil: 'Svarstil',
  lokation: 'Lokation', batteri: 'Privatliv & batteri',
  tjenester: 'Tjenester', notifikationer: 'Notifikationer', enheder: 'Enheder',
  konto: 'Konto', avanceret: 'Avanceret',
}

type FragmentId =
  | 'udseende' | 'sprog' | 'svarstil' | 'hukommelse'
  | 'sanser' | 'lokation' | 'batteri'
  | 'enheder' | 'tjenester' | 'notifikationer' | 'google' | 'forbind'
  | 'konto' | 'data'
  | 'status' | 'diagnostik' | 'chat' | 'boble'

export function SettingsScreen({ onClose }: { onClose?: () => void }) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const { t, setLocale } = useI18n()
  const { config, signOut, signInWithToken } = useAuth()
  const [dataOpen, setDataOpen] = useState(false)
  const [memoryOpen, setMemoryOpen] = useState(false)
  const [privacyOpen, setPrivacyOpen] = useState(false)
  const connectivity = useConnectivity(config ?? null)
  const [qrOpen, setQrOpen] = useState(false)
  const insets = useSafeAreaInsets()
  const [diagnostic, setDiagnostic] = useState('Ikke testet')
  const [presenceDiagnostic, setPresenceDiagnostic] = useState('')
  const [googleBusy, setGoogleBusy] = useState(false)
  const [googleMessage, setGoogleMessage] = useState('')
  const [profile, setProfile] = useState<AccountProfile | null>(null)
  const [connectors, setConnectors] = useState<Connector[]>([])
  const [connectorsLoading, setConnectorsLoading] = useState(false)
  const [pendingId, setPendingId] = useState<string | null>(null)
  const [persistBubble, setPersistBubble] = useState(false)
  const [bubbleOk, setBubbleOk] = useState(false)
  const [locPrecision, setLocPrecision] = useState<LocationPrecision>('off')
  const [batterySaver, setBatterySaver] = useState(false)
  const [fullThinking, setFullThinking] = useState(false)
  const [cameraShutterSound, setCameraShutterSound] = useState(true)
  const [deviceRows, setDeviceRows] = useState<DevicePresenceRow[]>([])
  const [currentDeviceName, setCurrentDeviceName] = useState('')
  const [routeTargetName, setRouteTargetName] = useState('')
  const [outboxCount, setOutboxCount] = useState(0)
  const [soeg, setSoeg] = useState('')
  const [aaben, setAaben] = useState<SettingsPunktId | 'konto' | null>(null)
  // Vaerdierne paa raekkerne. `svarstil` og notifikationerne bor inde i deres
  // egne sektioner, som foerst monteres naar ruden aabnes — saa raekken ville
  // staa uden vaerdi indtil man havde besoegt den. De hentes derfor her.
  const [svarstil, setSvarstil] = useState<Svarstil | null>(null)
  const [pushTil, setPushTil] = useState<boolean | null>(null)
  useEffect(() => { void bubble.isSupported().then(setBubbleOk) }, [])
  useEffect(() => { void loadBubblePersist().then(setPersistBubble) }, [])
  useEffect(() => { void loadPrecision().then(setLocPrecision) }, [])
  useEffect(() => { void loadBatterySaver().then(setBatterySaver) }, [])
  useEffect(() => { void loadFullThinking().then(setFullThinking) }, [])
  useEffect(() => { void loadCameraPrefs().then((prefs) => setCameraShutterSound(prefs.shutterSound)) }, [])
  useEffect(() => {
    let active = true
    setOutboxCount(0)
    void loadOutbox(config).then(items => { if (active) setOutboxCount(items.length) })
    return () => { active = false }
  }, [config])
  useEffect(() => {
    if (!config) return
    let levende = true
    void hentSvarstil(config).then((v) => { if (levende) setSvarstil(v) }).catch(() => undefined)
    void apiFetch<{ preferences: Record<string, boolean> }>(config, '/notifications/preferences')
      .then((r) => {
        if (!levende) return
        const p = r?.preferences || {}
        setPushTil(Object.values(p).some(Boolean))
      })
      .catch(() => undefined)
    return () => { levende = false }
  }, [config])

  useEffect(() => {
    if (!config) return
    let alive = true
    getAccountMe(config).then((p) => {
      if (!alive) return
      setProfile(p)
      if (p.language === 'da' || p.language === 'en' || p.language === 'auto') setLocale(p.language)
    }).catch(() => undefined)
    setConnectorsLoading(true)
    listConnectors(config)
      .then((items) => { if (alive) setConnectors(items) })
      .catch(() => undefined)
      .finally(() => { if (alive) setConnectorsLoading(false) })
    return () => { alive = false }
  }, [config])

  const toggleConnector = async (c: Connector, next: boolean) => {
    if (!config) return
    setPendingId(c.id)
    setConnectors((cur) => cur.map((i) => (i.id === c.id ? { ...i, enabled: next } : i)))
    try {
      await setConnectorEnabled(config, c.id, next)
    } catch {
      setConnectors((cur) => cur.map((i) => (i.id === c.id ? { ...i, enabled: !next } : i)))
    } finally {
      setPendingId(null)
    }
  }

  const checkApi = async () => {
    if (!config) { setDiagnostic('Ikke forbundet'); return }
    try {
      setDiagnostic((await health(config.apiBaseUrl)) ? 'API svarer' : 'API svarer ikke')
    } catch {
      setDiagnostic('Kunne ikke kontakte API')
    }
  }

  const checkPresence = async () => {
    if (!config) { setPresenceDiagnostic('Ikke forbundet'); return }
    try {
      const snap = await getPresenceDebug(config)
      const identity = await getOrCreateDeviceIdentity()
      const deviceSummary = summarizeDevices(snap, identity.deviceId)
      setDeviceRows(deviceSummary.rows)
      setCurrentDeviceName(deviceSummary.current?.label ?? identity.deviceName)
      setRouteTargetName(deviceSummary.routeTarget?.label ?? '')
      const first = snap.devices?.[0]
      const ranked = snap.ranked?.[0]
      setPresenceDiagnostic([
        snap.summary,
        first ? `Denne/nyeste: ${first.device_name || first.platform} · ${first.foreground ? 'aktiv' : 'baggrund'} · ${first.network}` : '',
        ranked ? `Router vælger: ${ranked.platform} · score ${ranked.score}` : ''
      ].filter(Boolean).join('\n'))
    } catch {
      setPresenceDiagnostic('Kunne ikke hente device-presence')
    }
  }

  const linkGoogle = async () => {
    if (!config || googleBusy) return
    setGoogleBusy(true)
    setGoogleMessage('Åbner Google...')
    try {
      const start = await googleLinkStart(config)
      if (!start.authorize_url || !start.nonce) {
        setGoogleMessage('Google-link er ikke konfigureret på serveren.')
        return
      }
      await Linking.openURL(start.authorize_url)
      setGoogleMessage('Godkend i browseren - venter...')
      for (let i = 0; i < GOOGLE_LINK_POLL_ATTEMPTS; i += 1) {
        const result = await googleLoginResult(config.apiBaseUrl, start.nonce).catch(
          (): GoogleLoginResult => ({ status: 'pending' })
        )
        if (result.status === 'ok') { setGoogleMessage('Google-konto forbundet'); return }
        if (result.status === 'error') { setGoogleMessage('Kunne ikke forbinde Google-konto.'); return }
        await sleep(GOOGLE_LINK_POLL_MS)
      }
      setGoogleMessage('Timeout - prøv igen.')
    } catch {
      setGoogleMessage('Kunne ikke nå serveren.')
    } finally {
      setGoogleBusy(false)
    }
  }

  const linked = !!profile?.google_linked
  const healthTiles = buildSettingsHealthTiles({
    connectivity,
    pushEnabled: true,
    microphoneAvailable: true,
    cameraAvailable: true,
    locationPrecision: locPrecision,
    currentDeviceName,
    routeTargetName,
    outboxCount
  }, t)

  // Hvert punkt er nu en node i en GRUPPE frem for en fri sektion i en flad
  // liste. Rækkefølgen og søgeordene ejes af `settingsGrupper` — én kilde,
  // så skærmen og testen ikke kan drive fra hinanden.
  // De gamle sektioner, uroerte. De er nu FRAGMENTER der saettes sammen bag
  // raekkerne — samme knapper og kontakter, bare bag ét tryk i stedet for
  // udfoldet i listen.
  // Ordene bor i `settingsGrupper` — se `settingsVaerdier`.
  const vaerdier = settingsVaerdier({
    temaTilstand: tokens.mode,
    sprog: (profile?.language as 'da' | 'en' | 'auto' | undefined) ?? null,
    svarstil: svarstil ? (SVARSTILE.find((v) => v.value === svarstil)?.navn ?? null) : null,
    kameraLyd: cameraShutterSound,
    lokation: locPrecision,
    batteriSparer: batterySaver,
    aktiveTjenester: connectorsLoading ? null : connectors.filter((c) => c.enabled).length,
    pushTil,
    antalEnheder: deviceRows.length,
  })

  // Tre punkter har allerede deres EGEN fuldskaerm — de skal ikke ligge bag en
  // ekstra rude, det ville vaere to tryk til det samme.
  const aabnPunkt = (id: SettingsPunktId) => {
    if (id === 'hukommelse') return setMemoryOpen(true)
    if (id === 'sanser') return setPrivacyOpen(true)
    if (id === 'data') return setDataOpen(true)
    setAaben(id)
  }

  const fragment: Record<FragmentId, ReactNode> = {
    udseende: (
      <>
        <AppearanceSection />
      </>
    ),
    sprog: (
      <>
        <LanguageSection config={config ?? null} currentLanguage={profile?.language} />
      </>
    ),
    svarstil: (
      <>
        <SvarstilSection config={config ?? null} />
      </>
    ),
    hukommelse: (
      <>
        <Text style={styles.sectionTitle}>Hukommelse</Text>
        <Pressable
          accessibilityRole="button"
          onPress={() => setMemoryOpen(true)}
          style={({ pressed }) => [styles.card, styles.rowCard, pressed && styles.pressedRow]}
        >
          <View style={styles.rowText}>
            <Text style={styles.rowLabel}>Hukommelse</Text>
            <Text style={styles.muted}>Se hvad Jarvis husker, før du eksporterer eller sletter.</Text>
          </View>
          <Text style={styles.chevron}>›</Text>
        </Pressable>
      </>
    ),
    sanser: (
      <>
        <Text style={styles.sectionTitle}>Sanser & privatliv</Text>
        <Pressable
          accessibilityRole="button"
          onPress={() => setPrivacyOpen(true)}
          style={({ pressed }) => [styles.card, styles.rowCard, pressed && styles.pressedRow]}
        >
          <View style={styles.rowText}>
            <Text style={styles.rowLabel}>Sensor-dashboard</Text>
            <Text style={styles.muted}>Kamera, mikrofon, lokation, baggrund, boble og batteri samlet.</Text>
          </View>
          <Text style={styles.chevron}>›</Text>
        </Pressable>
      </>
    ),
    lokation: (
      <>
        <Text style={styles.sectionTitle}>Lokation</Text>
        <View style={styles.card}>
          <Text style={styles.value}>Del lokation med Jarvis</Text>
          <View style={styles.locRow}>
            {(['off', 'city', 'area', 'now', 'precise', 'background'] as LocationPrecision[]).map((p) => (
              <Pressable
                key={p}
                accessibilityRole="button"
                onPress={() => { setLocPrecision(p); void savePrecision(p) }}
                style={[styles.locChip, locPrecision === p && styles.locChipOn]}
              >
                <Text style={[styles.locChipText, locPrecision === p && styles.locChipTextOn]}>
                  {precisionLabel(p)}
                </Text>
              </Pressable>
            ))}
          </View>
          <Text style={styles.muted}>
            {locPrecision === 'off'
              ? 'Jarvis kan ikke se hvor du er. Ingen GPS- eller IP-opslag.'
              : locPrecision === 'city'
                ? 'By-niveau via IP — fx "Svendborg". Batterivenligt, ingen GPS.'
                : locPrecision === 'area'
                  ? 'Område/by-region via IP. Stadig batterivenligt og uden GPS.'
                  : locPrecision === 'now'
                    ? 'Henter et friskt GPS-fix én gang og deler det med Jarvis.'
                    : locPrecision === 'background'
                      ? 'Mest præcis og dyrest: Jarvis må bruge lokation i baggrund når OS tillader det.'
                      : 'Præcis (gade) via GPS — fx "Toftegårdsvej, Svendborg". Kun mens appen er åben.'}
          </Text>
        </View>
      </>
    ),
    batteri: (
      <>
        <Text style={styles.sectionTitle}>Batteri</Text>
        <View style={styles.card}>
          <View style={styles.bubbleRow}>
            <Text style={styles.value}>Batterioptimering</Text>
            <Switch
              value={batterySaver}
              onValueChange={(on) => {
                setBatterySaver(on)
                void saveBatterySaver(on)
              }}
              trackColor={{ true: tokens.color.accent, false: tokens.color.bg3 }}
            />
          </View>
          <Text style={styles.muted}>Reducerer live-stream, polling og præcis GPS når Jarvis kan hente state igen senere.</Text>
        </View>

        {/* Tankestrømmen: standarden er ChatGPT-agtig (kun halen), hele
            strømmen er et tilvalg for den avancerede bruger. */}
      </>
    ),
    enheder: (
      <>
        <Text style={styles.sectionTitle}>{t('devices.section')}</Text>
        <View style={styles.card}>
          <Text style={styles.value}>{t('devices.current', { name: currentDeviceName || t('devices.none') })}</Text>
          <Text style={styles.muted}>
            {routeTargetName ? t('devices.routeNow', { name: routeTargetName }) : t('devices.routeHint')}
          </Text>
          {deviceRows.slice(0, 3).map((row) => (
            <Text key={row.key} style={styles.deviceLine}>
              {row.current ? '• ' : ''}{row.label}{row.routeTarget ? ' → valgt' : ''} · {row.detail}
            </Text>
          ))}
          <Pressable accessibilityRole="button" onPress={checkPresence} style={styles.secondaryButton}>
            <Text style={styles.secondaryButtonText}>{t('devices.refresh')}</Text>
          </Pressable>
        </View>
      </>
    ),
    tjenester: (
      <>
        <Text style={styles.sectionTitle}>Tilsluttede tjenester</Text>
        <View style={styles.card}>
          {connectorsLoading ? (
            <ActivityIndicator color={tokens.color.accent} style={styles.loader} />
          ) : connectors.length === 0 ? (
            <Text style={styles.muted}>Ingen plugins</Text>
          ) : (
            connectors.map((c, idx) => (
              <View key={c.id} style={[styles.connectorRow, idx > 0 ? styles.divider : null]}>
                <View style={styles.connectorInfo}>
                  <Text style={styles.connectorName} numberOfLines={1}>{c.name}</Text>
                  <Text style={styles.connectorMeta} numberOfLines={1}>{c.connected ? 'Forbundet' : c.category}</Text>
                </View>
                <Switch
                  value={c.enabled}
                  disabled={pendingId === c.id || c.status === 'coming_soon'}
                  onValueChange={(next) => void toggleConnector(c, next)}
                  trackColor={{ true: tokens.color.accent, false: tokens.color.bg3 }}
                />
              </View>
            ))
          )}
        </View>

        {/* Google */}
      </>
    ),
    notifikationer: (
      <>
        <NotificationsSection config={config ?? null} />
      </>
    ),
    google: (
      <>
        <Text style={styles.sectionTitle}>Google</Text>
        <View style={styles.card}>
          {linked ? (
            <Text style={styles.value}><Text style={styles.ok}>Google forbundet ✓</Text>  Du kan logge ind med Google.</Text>
          ) : (
            <Text style={styles.muted}>Forbind kontoen for Google-login fremover.</Text>
          )}
          <Pressable
            accessibilityRole="button"
            disabled={googleBusy}
            onPress={linkGoogle}
            style={[styles.secondaryButton, googleBusy ? styles.buttonDisabled : null]}
          >
            <Text style={styles.secondaryButtonText}>
              {googleBusy ? 'Forbinder...' : linked ? 'Forbind en anden Google-konto' : 'Forbind Google-konto'}
            </Text>
          </Pressable>
          {googleMessage ? <Text style={styles.message}>{googleMessage}</Text> : null}
        </View>

        {/* Diagnostik */}
      </>
    ),
    forbind: (
      <>
        {/* Forbind enhed (scan QR fra desktop) */}
        <Text style={styles.sectionTitle}>Forbind enhed</Text>
        <View style={styles.card}>
          <Text style={styles.value}><Text style={styles.ok}>Denne enhed er forbundet ✓</Text></Text>
          <Text style={styles.muted}>Skal du parre en ny telefon? Scan "Forbind mobil-app"-QR'en i Jarvis-desk.</Text>
          <Pressable accessibilityRole="button" onPress={() => setQrOpen(true)} style={styles.secondaryButton}>
            <Text style={styles.secondaryButtonText}>Scan QR</Text>
          </Pressable>
        </View>
      </>
    ),
    konto: (
      <>
        <Text style={styles.sectionTitle}>{t('settings.account')}</Text>
        <View style={styles.card}>
          <Text style={styles.cardEmail}>{profile?.email || config?.apiBaseUrl || 'Konto'}</Text>
          <View style={styles.badges}>
            {profile?.role ? <Text style={styles.badge}>{profile.role}</Text> : null}
            {profile?.tier ? <Text style={styles.badge}>{profile.tier}</Text> : null}
          </View>
          <Text style={[styles.connLine, connectivity === 'connected' ? styles.ok : connectivity === 'offline' ? styles.connBad : styles.connWarn]}>
            ● {CONN_LABEL[connectivity]}
          </Text>
        </View>
      </>
    ),
    data: (
      <>
        {/* Dine data. Egen skærm frem for et par rækker her: sletning er
            uigenkaldelig og fortjener plads til at forklare hvad man mister. */}
        <Text style={styles.sectionTitle}>Dine data</Text>
        <Pressable
          testID="open-data-controls"
          accessibilityRole="button"
          onPress={() => setDataOpen(true)}
          style={({ pressed }) => [styles.card, styles.rowCard, pressed && styles.pressedRow]}
        >
          <View style={styles.rowText}>
            <Text style={styles.rowLabel}>Datastyring</Text>
            <Text style={styles.muted}>Se, eksportér eller slet det Jarvis husker om dig.</Text>
          </View>
          <Text style={styles.chevron}>›</Text>
        </Pressable>
      </>
    ),
    status: (
      <>
        <Text style={styles.sectionTitle}>Status</Text>
        <View style={styles.healthGrid}>
          {healthTiles.map((tile) => (
            <View key={tile.label} style={styles.healthTile}>
              <View style={[styles.healthDot, tile.state === 'ok' ? styles.healthOk : tile.state === 'warn' ? styles.healthWarn : styles.healthOff]} />
              <Text style={styles.healthLabel}>{tile.label}</Text>
              <Text style={styles.healthValue} numberOfLines={1}>{tile.value}</Text>
            </View>
          ))}
        </View>
      </>
    ),
    diagnostik: (
      <>
        <Text style={styles.sectionTitle}>Diagnostik</Text>
        <View style={styles.card}>
          <Text style={styles.value}>{diagnostic}</Text>
          <Pressable accessibilityRole="button" onPress={checkApi} style={styles.secondaryButton}>
            <Text style={styles.secondaryButtonText}>Test API</Text>
          </Pressable>
          {presenceDiagnostic ? <Text style={styles.message}>{presenceDiagnostic}</Text> : null}
          <Pressable accessibilityRole="button" onPress={checkPresence} style={styles.secondaryButton}>
            <Text style={styles.secondaryButtonText}>Test device-presence</Text>
          </Pressable>
        </View>
      </>
    ),
    chat: (
      <>
        <Text style={styles.sectionTitle}>Chat</Text>
        <View style={styles.card}>
          <View style={styles.bubbleRow}>
            <Text style={styles.value}>Vis hele tankestrømmen</Text>
            <Switch
              value={fullThinking}
              onValueChange={(on) => {
                setFullThinking(on)
                void saveFullThinking(on)
              }}
              trackColor={{ true: tokens.color.accent, false: tokens.color.bg3 }}
            />
          </View>
          <Text style={styles.muted}>
            Som standard folder «Tænkte i X s» ud til den sidste del af tænkningen — nok til at
            følge tanken. Slår du dette til, hentes HELE ræsonneringen bag svaret, når du folder
            linjen ud. Den er markant længere, og den hentes kun når du selv beder om den.
          </Text>
        </View>
      </>
    ),
    boble: (
      <>
        {bubbleOk ? (
          <>
            <Text style={styles.sectionTitle}>Chatboble</Text>
            <View style={styles.card}>
              <View style={styles.bubbleRow}>
                <Text style={styles.value}>Vedvarende Jarvis-boble</Text>
                <Switch
                  value={persistBubble}
                  onValueChange={(on) => {
                    setPersistBubble(on)
                    void saveBubblePersist(on)
                    bubble.setPersistent(on, '', 'Jarvis')
                  }}
                  trackColor={{ true: tokens.color.accent, false: tokens.color.bg3 }}
                />
              </View>
              <Text style={styles.muted}>En flydende chat-head der altid er tilgængelig oven på andre apps.</Text>
            </View>
          </>
        ) : null}
      </>
    ),
  }

  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      <View style={styles.header}>
        <Text style={styles.heading}>{t('settings.title')}</Text>
        {onClose ? (
          <Pressable accessibilityRole="button" accessibilityLabel={t('settings.close')} onPress={onClose} hitSlop={8} style={styles.close}>
            <Text style={styles.closeX}>✕</Text>
          </Pressable>
        ) : null}
      </View>

      <ScrollView contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">

        {/* Soegning oeverst. Den der ved hvad de leder efter, behoever ikke
            forstaa grupperne; den der ikke goer, kan laese dem. Den filtrerer
            paa punkternes soegeord, saa «mikrofon» rammer raekken selv om den
            bor under Sanser. */}
        <TextInput
          testID="settings-soeg"
          accessibilityLabel="Søg i indstillinger"
          value={soeg}
          onChangeText={setSoeg}
          placeholder="Søg i indstillinger"
          placeholderTextColor={tokens.color.fg3}
          autoCorrect={false}
          autoCapitalize="none"
          style={styles.soeg}
        />

        {/* Kontoen som en RAEKKE. Foer var det et 76 px avatar midt paa
            skaermen; nu svarer den paa det samme plus om der ER forbindelse
            og til hvilken maskine — paa fire linjer i stedet for en skaermfuld. */}
        {!soeg.trim() ? (
          <SettingsKontoRaekke
            navn={profile?.name || profile?.email || 'Konto'}
            initialer={initials(profile?.name || profile?.email || '?')}
            forbundet={connectivity === 'connected'}
            vaert={routeTargetName || currentDeviceName}
            onPress={() => setAaben('konto')}
          />
        ) : null}

        {SETTINGS_GRUPPER.map((gruppe) => {
          const synlige = gruppe.punkter.filter((pkt) => matcherSoegning(pkt, soeg))
          if (!synlige.length) return null
          return (
            <SettingsGruppeKort key={gruppe.navn} navn={gruppe.navn}>
              {synlige.map((pkt, i) => (
                <SettingsRaekke
                  key={pkt.id}
                  navn={pkt.navn}
                  ikon={pkt.ikon}
                  vaerdi={vaerdier[pkt.id]}
                  foerste={i === 0}
                  sidste={i === synlige.length - 1}
                  onPress={() => aabnPunkt(pkt.id)}
                />
              ))}
            </SettingsGruppeKort>
          )
        })}

      </ScrollView>

      {/* Ruden bag raekken. Indholdet er de SAMME sektioner som foer — de
          ligger bag ét tryk i stedet for udfoldet i listen. */}
      <SettingsDetalje
        titel={DETALJE_TITEL[aaben ?? 'konto'] ?? ''}
        aaben={aaben !== null}
        onLuk={() => setAaben(null)}
      >
        {aaben === 'udseende' ? fragment.udseende : null}
        {aaben === 'sprog' ? fragment.sprog : null}
        {aaben === 'svarstil' ? fragment.svarstil : null}
        {aaben === 'lokation' ? fragment.lokation : null}
        {aaben === 'batteri' ? fragment.batteri : null}
        {aaben === 'tjenester' ? fragment.tjenester : null}
        {aaben === 'notifikationer' ? fragment.notifikationer : null}
        {/* Enheder og «forbind ny» hoerer sammen: man ser listen og parrer
            den naeste fra samme sted. */}
        {aaben === 'enheder' ? <>{fragment.enheder}{fragment.forbind}</> : null}
        {/* Kontoen: hvem er jeg, hvordan logger jeg ind, og hvordan gaar jeg ud. */}
        {aaben === 'konto' ? (
          <>
            {fragment.konto}
            {fragment.google}
            <Pressable accessibilityRole="button" onPress={() => void signOut()} style={styles.signOut}>
              <Text style={styles.signOutText}>Log ud</Text>
            </Pressable>
          </>
        ) : null}
        {/* Teknikken. Den er der stadig — den fylder bare ikke for en der lige
            har hentet appen. */}
        {aaben === 'avanceret' ? (
          <>{fragment.status}{fragment.diagnostik}{fragment.chat}{fragment.boble}</>
        ) : null}
      </SettingsDetalje>

      <Modal visible={dataOpen} animationType="slide" onRequestClose={() => setDataOpen(false)}>
        <DataControlsScreen onClose={() => setDataOpen(false)} />
      </Modal>

      <Modal visible={memoryOpen} animationType="slide" onRequestClose={() => setMemoryOpen(false)}>
        <MemoryScreen
          onClose={() => setMemoryOpen(false)}
          onOpenDataControls={() => {
            setMemoryOpen(false)
            setDataOpen(true)
          }}
        />
      </Modal>

      <Modal visible={privacyOpen} animationType="slide" onRequestClose={() => setPrivacyOpen(false)}>
        <SensorPrivacyScreen
          onClose={() => setPrivacyOpen(false)}
          rows={sensorRowsFromState({
            cameraShutterSound,
            locationPrecision: locPrecision,
            batterySaver,
            bubbleEnabled: persistBubble,
            microphoneAvailable: true
          })}
        />
      </Modal>

      <Modal visible={qrOpen} animationType="slide" onRequestClose={() => setQrOpen(false)}>
        <QrScanScreen
          onClose={() => setQrOpen(false)}
          onPaired={async (url, token) => {
            setQrOpen(false)
            try { await signInWithToken(url, token) } catch { /* fejl vises ikke kritisk her */ }
          }}
        />
      </Modal>
    </View>
  )
}

const makestyles = (tokens: Theme) => StyleSheet.create({
  identity: { alignItems: 'center', gap: 6, paddingVertical: tokens.spacing.lg },
  avatar: {
    width: 76, height: 76, borderRadius: 38,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: tokens.color.accent
  },
  avatarText: { color: tokens.color.bg0, fontSize: 26, fontWeight: '700' },
  identityName: { color: tokens.color.fg1, fontSize: 17, fontWeight: '700' },
  identityMail: { color: tokens.color.fg3, fontSize: 13 },
  healthGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: tokens.spacing.sm,
    marginBottom: tokens.spacing.sm
  },
  healthTile: {
    width: '48%',
    minHeight: 76,
    backgroundColor: tokens.color.bg1,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    borderColor: tokens.color.line,
    padding: tokens.spacing.md,
    gap: 4
  },
  healthDot: { width: 7, height: 7, borderRadius: 4 },
  healthOk: { backgroundColor: tokens.color.accent },
  healthWarn: { backgroundColor: tokens.color.warn },
  healthOff: { backgroundColor: tokens.color.fg3 },
  healthLabel: { color: tokens.color.fg3, fontSize: 11, fontWeight: '800', textTransform: 'uppercase' },
  healthValue: { color: tokens.color.fg1, fontSize: 14, fontWeight: '700' },
  rowCard: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  rowText: { flexShrink: 1, gap: 3 },
  rowLabel: { color: tokens.color.fg1, fontSize: 16 },
  chevron: { color: tokens.color.fg3, fontSize: 22, paddingLeft: tokens.spacing.sm },
  pressedRow: { opacity: 0.7 },
  root: { flex: 1, backgroundColor: tokens.color.bg0 },
  bubbleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  locRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10, marginBottom: 8 },
  locChip: {
    paddingVertical: 8, paddingHorizontal: 16, borderRadius: 999,
    backgroundColor: tokens.color.bg3, borderWidth: 1, borderColor: tokens.color.bg3,
  },
  locChipOn: { backgroundColor: tokens.color.accent, borderColor: tokens.color.accent },
  locChipText: { color: tokens.color.fg2, fontWeight: '600' },
  locChipTextOn: { color: '#0d1117' },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: tokens.spacing.lg,
    paddingVertical: tokens.spacing.md,
    borderBottomColor: tokens.color.line,
    borderBottomWidth: 1
  },
  heading: { color: tokens.color.fg1, fontSize: 22, fontWeight: '700' },
  close: { width: 32, height: 32, alignItems: 'center', justifyContent: 'center' },
  closeX: { color: tokens.color.fg2, fontSize: 18 },
  body: { padding: tokens.spacing.lg, paddingBottom: tokens.spacing.xl, gap: tokens.spacing.sm },
  card: {
    backgroundColor: tokens.color.bg1,
    borderRadius: tokens.radius.lg,
    padding: tokens.spacing.md,
    borderWidth: 1,
    borderColor: tokens.color.line
  },
  cardEmail: { color: tokens.color.fg1, fontSize: 16, fontWeight: '700' },
  badges: { flexDirection: 'row', gap: tokens.spacing.sm, marginTop: tokens.spacing.sm },
  badge: {
    color: tokens.color.fg2,
    backgroundColor: tokens.color.bg3,
    fontSize: 12,
    fontWeight: '700',
    paddingHorizontal: tokens.spacing.sm,
    paddingVertical: 2,
    borderRadius: tokens.radius.sm,
    overflow: 'hidden'
  },
  sectionTitle: {
    color: tokens.color.fg3,
    fontSize: 12,
    fontWeight: '700',
    textTransform: 'uppercase',
    marginTop: tokens.spacing.md,
    marginBottom: tokens.spacing.xs
  },
  /** Gruppens navn. Større end sektionens eget med vilje: der er nu TRE
   *  niveauer — gruppe, sektion, række — og de skal kunne ses på afstand. */
  groupTitle: {
    color: tokens.color.fg1,
    fontSize: 18,
    fontWeight: '700',
    marginTop: tokens.spacing.xl,
    marginBottom: tokens.spacing.xs
  },
  soeg: {
    backgroundColor: tokens.color.bg1,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    borderColor: tokens.color.line,
    color: tokens.color.fg1,
    fontSize: 15,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.md,
    marginBottom: tokens.spacing.sm
  },
  value: { color: tokens.color.fg1 },
  ok: { color: tokens.color.accentText, fontWeight: '700' },
  connLine: { marginTop: tokens.spacing.sm, fontSize: 13, fontWeight: '700' },
  connBad: { color: tokens.color.error },
  connWarn: { color: tokens.color.warn },
  muted: { color: tokens.color.fg3 },
  deviceLine: { color: tokens.color.fg2, fontSize: 13, lineHeight: 19, marginTop: tokens.spacing.sm },
  loader: { paddingVertical: tokens.spacing.sm },
  connectorRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: tokens.spacing.sm,
    gap: tokens.spacing.md
  },
  divider: { borderTopColor: tokens.color.line, borderTopWidth: 1 },
  connectorInfo: { flexShrink: 1 },
  connectorName: { color: tokens.color.fg1, fontWeight: '600' },
  connectorMeta: { color: tokens.color.fg3, fontSize: 12, marginTop: 2 },
  secondaryButton: {
    minHeight: 40,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: tokens.radius.md,
    borderColor: tokens.color.line,
    borderWidth: 1,
    marginTop: tokens.spacing.md
  },
  secondaryButtonText: { color: tokens.color.fg1, fontWeight: '700' },
  buttonDisabled: { opacity: 0.6 },
  message: { color: tokens.color.fg3, marginTop: tokens.spacing.sm },
  signOut: {
    minHeight: 48,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.bg3,
    marginTop: tokens.spacing.xl
  },
  signOutText: { color: tokens.color.error, fontWeight: '700' }
})
