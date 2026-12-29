import { memo, useEffect, useState } from 'react'
import { Pressable, StyleSheet, Text, View } from 'react-native'
import { ChevronRight } from 'lucide-react-native'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { GlidendeTekst } from './GlidendeTekst'
import { RullendeUr } from './RullendeTal'
import { AnimeretPuls } from './AnimeretPuls'

/**
 * Desk Chats levende flow (22/12-2026): den ENE aktive rundelinje — logo, rundens titel, turens ur og pil — og
 * syntesen som tekst UNDER den. Før stod syntesen øverst og en to-delt «Tænker | </> …»-række under den, uden ur
 * (målt på telefonen mod desk billede for billede).
 */
export const ChatFlowActivity = memo(function ChatFlowActivity({
  synthesis, round, ptc, turStart, expandable, onExpand,
}: {
  synthesis?: string
  round: string
  ptc?: string
  /** Turens starttidspunkt (ms). Uret er HELE turens tid, som i desk. Udeladt = intet ur. */
  turStart?: number | null
  expandable?: boolean
  onExpand?: () => void
}) {
  const theme = useTheme()
  const styles = useStyles(makeStyles)
  // Uret tikker HER og ikke i stream-tilstanden, så kun denne linje tegnes om (som i `InlineToolGroup`).
  const [, tick] = useState(0)
  useEffect(() => {
    if (turStart == null) return
    const iv = setInterval(() => tick((n) => n + 1), 250)
    return () => clearInterval(iv)
  }, [turStart])
  const sek = turStart == null ? null : Math.max(0, Math.floor((Date.now() - turStart) / 1000))
  return (
    <View style={styles.wrap} testID="chat-flow-activity" accessibilityRole="text">
      <View style={styles.round}>
        <AnimeretPuls size={15} farve={theme.color.accent} testID="chat-flow-puls" />
        <View style={styles.label}><GlidendeTekst text={round} aktiv style={styles.roundText} numberOfLines={1} /></View>
        {ptc ? <Text style={styles.roundText} testID="active-ptc">{ptc}</Text> : null}
        {sek != null ? <RullendeUr sek={sek} farve={theme.color.fg2} tegnFarve={theme.color.fg3} /> : null}
        {expandable ? (
          <Pressable
            testID="chat-flow-round-fold"
            accessibilityRole="button"
            accessibilityLabel="Vis arbejdet"
            onPress={onExpand}
            hitSlop={8}
          >
            <ChevronRight size={16} color={theme.color.fg3} strokeWidth={1.75} />
          </Pressable>
        ) : null}
      </View>
      {synthesis ? (
        <Text style={styles.synthesis} numberOfLines={3} testID="chat-flow-live-synthesis">
          {synthesis}
        </Text>
      ) : null}
    </View>
  )
})

const makeStyles = (theme: Theme) => StyleSheet.create({
  wrap: { marginHorizontal: theme.spacing.lg, paddingTop: 3, gap: 5, overflow: 'hidden' },
  synthesis: { color: theme.color.fg1, fontSize: 15, lineHeight: 21 },
  round: { flexDirection: 'row', alignItems: 'center', gap: 7, minHeight: 21 },
  label: { flexShrink: 1, minWidth: 0 },
  roundText: { color: theme.color.fg2, fontSize: 13 },
})
