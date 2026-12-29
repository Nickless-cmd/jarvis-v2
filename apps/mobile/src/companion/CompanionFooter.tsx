import { useStyles, type Theme } from '../theme/ThemeContext'
import { useEffect, useState } from 'react'
import { Pressable, StyleSheet, Text, View } from 'react-native'
import { useI18n } from '../i18n/I18nContext'
import type { Connectivity } from '../lib/useConnectivity'
import { Choice, Sheet, useSheetStyles } from './Sheet'

export type Connection = { connectivity: Connectivity; reconnecting: boolean; outboxCount: number }

type Props = {
  status: string
  online: boolean
  network?: Connection
  access: () => void
  compact: boolean
}

// Keep the header and scroll anchor still when connectivity changes.
export function CompanionFooter({ status, online, network, access, compact }: Props) {
  const s = useStyles(styles)
  const ui = useSheetStyles()
  const { t, resolvedLocale } = useI18n()
  const [detail, setDetail] = useState(false)
  const count = network?.outboxCount ?? 0
  const kind = network && network.connectivity !== 'connected'
    ? network.connectivity : network?.reconnecting ? 'stream' : undefined
  const changed = !!kind || count > 0
  const da = resolvedLocale === 'da'
  const queue = count ? count + (da ? ' i kø' : ' queued') : ''
  const state = kind === 'offline' ? 'Offline' : kind ? (da ? 'Genforbinder' : 'Reconnecting') : ''
  const text = ['Jarvis', changed ? state : status, queue].filter(Boolean).join(' · ')
  const close = () => setDetail(false)
  useEffect(() => { if (!changed) setDetail(false) }, [changed])
  if (compact && !changed) return null
  return (
    <View style={s.footer}>
      <View style={[s.dot, { backgroundColor: changed ? '#efbf7b' : online ? '#73dec0' : '#90a29f' }]} />
      {changed ? (
        <Pressable hitSlop={6} accessibilityRole="button" onPress={() => setDetail(true)} style={s.status}>
          <Text style={s.issue} accessibilityLiveRegion="polite">{text}</Text>
        </Pressable>
      ) : <Text style={[s.status, s.normal]}>{text}</Text>}
      <Text style={s.normal}>·</Text>
      <Pressable hitSlop={7} accessibilityRole="button" onPress={access} style={{ paddingHorizontal: 5 }}>
        <Text style={s.access}>Adgange</Text>
      </Pressable>
      {detail && changed && (
        <Sheet close={close} title={kind ? t('offline.title.' + kind) : queue} eyebrow="Jarvis">
          {kind && <Text style={ui.body}>{t('offline.body.' + kind)}</Text>}
          {count > 0 && <Text style={ui.note}>{t('offline.queue', { count })}</Text>}
          <Choice title={da ? 'Færdig' : 'Done'} action={close} />
        </Sheet>
      )}
    </View>
  )
}

const styles = ({color}: Theme) => StyleSheet.create({
  footer: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, marginTop: 8 },
  dot: { width: 6, height: 6, borderRadius: 3 },
  status: { flexShrink: 1 },
  normal: { fontSize: 12, color: color.fg2, lineHeight: 19 },
  issue: { fontSize: 12, color: color.warn, lineHeight: 19 },
  access: { fontSize: 12, color: color.accentText, lineHeight: 19 },
})

