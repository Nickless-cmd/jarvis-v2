import { memo, useState } from 'react'
import { Alert, Image, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native'
import { planlaegPreview } from '../lib/filePreview'
import { aabnUdgivetFil, blokUrl } from '../lib/aabnFil'
import { FileText, Play } from 'lucide-react-native'
import { useAuth } from '../state/AuthContext'
import { WidgetVedhaeftning, erWidget } from './WidgetVedhaeftning'
import { AuthImage } from './AuthImage'
import { AuthVideo } from './AuthVideo'
import type { PersistedBlock } from '../lib/persistedBlocks'
import { tokens } from '../theme/tokens'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { FullscreenImagePreview } from './FullscreenImagePreview'

/**
 * Vedhæftninger på en besked — tegnet OVER boblen, ikke inde i den.
 *
 * Sådan gør ChatGPT: billedet står som en stor afrundet flade, og teksten
 * ligger som sin egen boble nedenunder. Det er den rigtige vej rundt, fordi
 * billedet ofte ER beskeden, og en boble omkring et billede bare tilføjer en
 * ramme ingen har brug for.
 *
 * Blokkene bærer kun en REFERENCE. Billedet hentes over det user-scopede
 * /attachments/image/{id} med brugerens eget token — ingen billeddata har
 * nogensinde ligget i beskeden, og adgangskontrollen bliver derfor spurgt
 * hver gang.
 *
 * Komponenten tegner BAADE brugerens uploads og assistentens udgivne billeder.
 * Det var kilden til en fejl: den var stilet til højre side alene, så et
 * billede Jarvis havde lavet havnede i brugerens side og så ud som om brugeren
 * havde sendt det. Derfor `side` — målt 13/9-2026 på telefonen.
 */
export const MessageAttachments = memo(function MessageAttachments({ items, side = 'right', kantlos = false }: {
  items: PersistedBlock[]
  /** Hvilken side af tråden vedhæftningen hører til. */
  side?: 'left' | 'right'
  /**
   * Uden egen kant-margin.
   *
   * Blokken er flyttet IND i beskeden (GPT-formen, 27/9-2026): teksten,
   * billedet og handlingsrækken er nu ÉN besked, og så ejer `MessageBubble`
   * afstanden ud til kanten. Uden dette blev marginen lagt på to gange, og
   * billedet stod ikke på linje med teksten ovenover.
   */
  kantlos?: boolean
}) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const { config } = useAuth()
  const { width: windowWidth } = useWindowDimensions()
  const [preview, setPreview] = useState<{
    uri: string
    title: string
    filnavn: string
    mime: string
  } | null>(null)
  const [valgteBilleder, setValgteBilleder] = useState<Record<string, number>>({})
  if (!items.length) return null

  const storBredde = Math.min(400, windowWidth - 48)
  const tegnBillede = (b: PersistedBlock, miniature = false, onSelect?: () => void, stor = false) => {
    const id = String(b.attachment_id ?? '') || String(b.filename ?? '')
    const direkte = String(b.src || '')
    const fraServer = config?.apiBaseUrl ? blokUrl(b, config.apiBaseUrl) : ''
    const adresse = direkte || fraServer
    if (!adresse) return null
    return (
      <Pressable
        key={id}
        testID={miniature ? `attachment-choice-${id}` : `attachment-open-${id}`}
        accessibilityRole="imagebutton"
        accessibilityLabel={miniature ? `Vælg ${b.filename || 'billede'}` : `Åbn ${b.filename || 'billede'}`}
        onPress={() => onSelect
          ? onSelect()
          : setPreview({ uri: fraServer || adresse, title: b.filename || 'Billede',
              filnavn: String(b.filename || ''), mime: String(b.mime_type || '') })}
      >
        {direkte ? (
          <Image
            testID={miniature ? undefined : `attachment-image-${id}`}
            source={{ uri: direkte }}
            style={miniature ? styles.miniature : stor ? [styles.image, { width: storBredde, height: storBredde }] : styles.image}
            resizeMode={stor ? 'contain' : 'cover'}
          />
        ) : config ? (
          <AuthImage
            testID={miniature ? undefined : `attachment-image-${id}`}
            config={config}
            url={adresse}
            navn={id}
            style={miniature ? styles.miniature : stor ? [styles.image, { width: storBredde, height: storBredde }] : styles.image}
            resizeMode={stor ? 'contain' : 'cover'}
          />
        ) : null}
      </Pressable>
    )
  }

  return (
    <View
      testID="attachment-wrap"
      style={[styles.wrap, kantlos && styles.kantlos, side === 'left' ? styles.venstre : styles.hoejre]}
    >
      {items.map((b) => {
        // En UDGIVET fil har ingen attachment_id — den baerer sin egen url.
        // Noeglen maa derfor falde tilbage paa navnet, ellers ville alle
        // udgivne filer i samme tur dele noeglen '' og React tegne én.
        const id = String(b.attachment_id ?? '') || String(b.filename ?? '')
        if (('mcp_app' in b && b.mcp_app) || /(?:^|;)\s*profile\s*=\s*["']?mcp-app(?:["']?\s*(?:;|$))/i.test(String(b.mime_type || ''))) {
          return <Text key={id}>MCP App er midlertidigt utilgængelig.</Text>
        }
        if (b.type === 'image') {
          const groupId = String(b.tool_use_id || '')
          const valg = side === 'left' && b.kilde === 'generated' && groupId
            ? items.filter((item) => item.type === 'image' && item.kilde === 'generated' && item.tool_use_id === groupId)
            : []
          if (valg.length < 2) return tegnBillede(b, false, undefined, side === 'left' && b.kilde === 'generated')
          if (b !== valg[0]) return null
          return (
            <View key={id} testID="generated-image-gallery" style={styles.galleri}>
              {tegnBillede(valg[Math.min(valgteBilleder[groupId] ?? 0, valg.length - 1)]!, false, undefined, true)}
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.valg}>
                {valg.map((billede, index) => tegnBillede(billede, true,
                  () => setValgteBilleder((current) => ({ ...current, [groupId]: index }))))}
              </ScrollView>
            </View>
          )
        }
        // En genereret text/html er en WIDGET. Grenen ligger foer fil-kortet,
        // for serveren giver den typen `file` med vilje: en ny bloktype ville
        // falde igennem i en aeldre app, og saa forsvandt fladen helt. Som
        // `file` ville en gammel app vise et kort — ringere, men synligt.
        if (erWidget(b as never)) return <WidgetVedhaeftning key={id} blok={b as never} />
        if (b.type === 'video') {
          // En video skal SES, ikke hentes. Foer 28/9-2026 faldt den igennem
          // til fil-kortet nedenfor: `filePreview` kendte godt `mp4` og
          // skrev «Video», men som en FIL man kunne aabne i et andet program.
          const videoUrl = config?.apiBaseUrl ? blokUrl(b, config.apiBaseUrl) : ''
          if (!videoUrl || !config) return null
          return (
            <View key={id} style={styles.videoRamme}>
              <AuthVideo
                config={config}
                url={videoUrl}
                navn={id || 'video'}
                testID={`attachment-video-${id}`}
              />
            </View>
          )
        }
        // Codex lavede billeder. Resten fik et generisk ikon uden at sige HVAD
        // det var — en PDF og en zip så ens ud. Planen siger nu typen, og om
        // filen kan vises inde i appen eller hører til i systemets fremviser.
        const plan = planlaegPreview(String(b.filename || ''), String((b as { mime_type?: string }).mime_type || ''), Number(b.size_bytes || 0))
        // TRYKBAR. Kortet viste foer navn og type og kunne ikke aabnes — en
        // fil man kan se og ikke naa. `/files` kraever token, saa et browser-
        // tryk ville give 401; appen henter den selv og viser telefonens kopi.
        const isAudio = String(b.mime_type || '').startsWith('audio/') || /\.(mp3|wav|m4a|aac|ogg|opus|flac)$/i.test(String(b.filename || ''))
        const filUrl = config?.apiBaseUrl ? blokUrl(b, config.apiBaseUrl) : ''
        return (
          <Pressable
            key={id}
            testID={`attachment-file-${id}`}
            accessibilityRole={filUrl ? 'button' : undefined}
            accessibilityLabel={filUrl ? `${isAudio ? 'Afspil' : 'Åbn'} ${b.filename || 'fil'}` : undefined}
            disabled={!filUrl}
            onPress={() => {
              if (!filUrl || !config) return
              void aabnUdgivetFil(
                config, filUrl, String(b.filename || 'fil'),
                String((b as { mime_type?: string }).mime_type || ''),
              ).catch(() => Alert.alert('Kunne ikke åbne filen', 'Tjek forbindelsen og at telefonen har en app til denne filtype.'))
            }}
            style={styles.file}
          >
            {isAudio ? <Play size={18} color={tokens.color.accentText} strokeWidth={1.8} />
              : <FileText size={18} color={tokens.color.fg2} strokeWidth={1.8} />}
            <View style={styles.fileMeta}>
              <Text style={styles.fileName} numberOfLines={1}>
                {b.filename || 'fil'}
              </Text>
              <Text testID={`attachment-kind-${id}`} style={styles.fileKind}>
                {isAudio ? 'Afspil lyd' : plan.etiket}
                {!isAudio && plan.slags === 'system' ? ' · åbnes i telefonen' : ''}
              </Text>
            </View>
            {typeof b.size_bytes === 'number' && b.size_bytes > 0 ? (
              <Text style={styles.fileSize}>{formatSize(b.size_bytes)}</Text>
            ) : null}
          </Pressable>
        )
      })}
      {preview ? (
        <FullscreenImagePreview
          visible
          uri={preview.uri}
          title={preview.title}
          filnavn={preview.filnavn}
          mime={preview.mime}
          onClose={() => setPreview(null)}
        />
      ) : null}
    </View>
  )
})

/** 1536 → «1,5 kB». Dansk komma, og aldrig flere cifre end nogen orker at læse. */
export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  const units = ['kB', 'MB', 'GB']
  let value = bytes / 1024
  let i = 0
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024
    i++
  }
  const rounded = Math.round(value * 10) / 10
  const text = Number.isInteger(rounded) ? String(rounded) : String(rounded).replace('.', ',')
  return `${text} ${units[i]}`
}

const makestyles = (tokens: Theme) => StyleSheet.create({
  wrap: {
    gap: tokens.spacing.sm,
    marginHorizontal: tokens.spacing.lg,
    marginBottom: tokens.spacing.xs,
    maxWidth: '82%'
  },
  // Assistenten skriver fra venstre, brugeren fra højre. Siden ligger her og
  // ikke i `wrap`, så der ikke findes en standard der kan blive forkert.
  venstre: { alignSelf: 'flex-start', alignItems: 'flex-start', maxWidth: '100%' },
  hoejre: { alignSelf: 'flex-end', alignItems: 'flex-end' },
  // Inde i beskeden: `MessageBubble` ejer afstanden ud til kanten.
  kantlos: { marginHorizontal: 0, marginBottom: 0 },
  image: {
    width: 240,
    height: 240,
    borderRadius: tokens.radius.lg,
    backgroundColor: tokens.color.bg2
  },
  galleri: { gap: tokens.spacing.sm },
  videoRamme: { width: '100%' },
  valg: { gap: tokens.spacing.sm },
  miniature: {
    width: 58, height: 58, borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.bg2,
  },
  file: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: tokens.spacing.sm,
    backgroundColor: tokens.color.bg2,
    borderRadius: tokens.radius.md,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.sm,
    maxWidth: '100%'
  },
  fileMeta: { flex: 1, minWidth: 0 },
  fileKind: { color: tokens.color.fg3, fontSize: 11 },
  fileName: { color: tokens.color.fg1, fontSize: 14, flexShrink: 1 },
  fileSize: { color: tokens.color.fg3, fontSize: 12 }
})
