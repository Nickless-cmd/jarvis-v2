import type { ToolItem } from '../lib/toolGroup'
import { InlineToolGroup } from './InlineToolGroup'
import { memo, useEffect, useRef } from 'react'
import { Animated, Easing, Pressable, StyleSheet, Text, View } from 'react-native'
import { ChevronDown, ChevronRight } from 'lucide-react-native'
import { useReducedMotion } from '../lib/useReducedMotion'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { GlidendeTekst } from './GlidendeTekst'
import { AnimeretPuls } from './AnimeretPuls'
import { RullendeTokens } from './RullendeTal'
import { formatTid } from '../lib/arbejdslinje'

/** Turens arbejdsdør. Svaret ligger udenfor og bliver altid synligt. */
export const TurnHeader = memo(function TurnHeader({
  label, ptc, live, open, onToggle, tokens: tokenCount, sekunder, steps, companion, gutter, commands,
}: {
  label: string
  ptc?: string
  live: boolean
  open: boolean
  onToggle: () => void
  tokens?: number
  /** Turens samlede tid (desk: «Arbejdet 12s ›»). Udeladt/0 = intet ur. */
  sekunder?: number | null
  steps?: number
  companion?: boolean
  gutter?: number
  commands?: ToolItem[]
}) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const reduced = useReducedMotion()
  const caretLight = useRef(new Animated.Value(1)).current
  // Indgangen (desk `rv-tur-glid-ind`): et LEVENDE hoved fader ind og glider de sidste 6 px op. Gemte hoveder (genindlæsning)
  // står straks. Startværdien afgøres ved montering, så en gemt tur aldrig blinker.
  const startLive = useRef(live && !reduced).current
  const entre = useRef(new Animated.Value(startLive ? 0 : 1)).current
  const entreGlid = useRef(new Animated.Value(startLive ? 6 : 0)).current
  useEffect(() => {
    if (!startLive) return
    Animated.parallel([
      Animated.timing(entre, { toValue: 1, duration: 220, easing: Easing.out(Easing.ease), useNativeDriver: true }),
      Animated.timing(entreGlid, { toValue: 0, duration: 220, easing: Easing.out(Easing.ease), useNativeDriver: true }),
    ]).start()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const tekst = label
  const demoTime = companion && !live && !!steps && label === 'Arbejdet'
  const time = sekunder && sekunder > 0 ? formatTid(sekunder) : ''
  const duration = time && demoTime ? 'i ' + time.replace(/(\d)([hms])/g, '$1 $2') : time
  useEffect(() => {
    if (!live || reduced) {
      caretLight.stopAnimation()
      caretLight.setValue(1)
      return
    }
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(caretLight, { toValue: 0.6, duration: 1125, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
      Animated.timing(caretLight, { toValue: 1, duration: 1125, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
    ]))
    loop.start()
    return () => loop.stop()
  }, [caretLight, live, reduced])
  return (
    <Animated.View
      style={[{ opacity: entre, transform: [{ translateY: entreGlid }] },
        commands && styles.info, commands && { marginHorizontal: gutter ?? tokens.spacing.lg, marginTop: 0, marginBottom: 9, paddingTop: 0 }]}
      testID="turn-header-entre"
    >
    <Pressable
      testID="turn-header"
      accessibilityRole="button"
      accessibilityLabel={`${tekst}${duration ? ' ' + duration : ''}${ptc ? ', ' + ptc : !live && steps ? ', ' + steps + ' trin' : ''}, ${open ? 'skjul' : 'vis'} arbejdet`}
      accessibilityState={{ expanded: open }}
      onPress={onToggle}
      style={[styles.row, !live && styles.info, gutter != null && { marginHorizontal: gutter },
        companion && !live && { marginTop: 0, marginBottom: 9 },
        commands && { paddingHorizontal: 0, borderWidth: 0, marginHorizontal: 0, marginVertical: 0 }]}
    >
      {/* Under arbejdet står det animerede logo foran teksten (desk: «◖◗ Arbejder»), og der er INTET at folde ud endnu —
          derfor ingen pil i den fase. Pilen hører til den færdige tur og til runder der kan foldes ud. */}
      {live ? <AnimeretPuls size={15} farve={tokens.color.accent} testID="hoved-puls" /> : null}
      {live ? null : (
        <Animated.View style={{ opacity: caretLight }}>
          {companion ? (
            <Text style={{ color: tokens.color.fg1, fontSize: 12 }}>{open ? '▼' : '▶'}</Text>
          ) : open
            ? <ChevronDown size={16} color={tokens.color.fg1} strokeWidth={1.8} />
            : <ChevronRight size={16} color={tokens.color.fg1} strokeWidth={1.8} />}
        </Animated.View>
      )}
      <View style={styles.tekst}>
        {live
          ? <GlidendeTekst text={tekst} aktiv style={styles.label} numberOfLines={1} />
          : <Text style={[styles.label, styles.summary]} numberOfLines={1}>{tekst}</Text>}
      </View>
      {sekunder != null && sekunder > 0 ? (
        <Text testID="turn-header-tid" style={demoTime ? styles.summary : styles.sekunder}>{duration}</Text>
      ) : null}
      {ptc ? <Text style={styles.sekunder} testID="turn-ptc">· {ptc}</Text> : !live && !!steps && <Text style={demoTime ? styles.summary : styles.sekunder} testID="turn-steps">· {steps} trin</Text>}
      {tokenCount != null && tokenCount > 0 ? (
        <View style={styles.meta}>
          <RullendeTokens tokens={tokenCount} farve={tokens.color.fg3} tegnFarve={tokens.color.fg3} />
          <Text style={styles.metaText}>tokens</Text>
        </View>
      ) : null}
    </Pressable>
    {commands && <InlineToolGroup items={commands} detailsOnly />}
    </Animated.View>
  )
})

const makestyles = (tokens: Theme) => StyleSheet.create({
  row: {
    marginHorizontal: tokens.spacing.lg,
    paddingVertical: 9,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  info: {
    marginVertical: 6, padding: 16, paddingVertical: 16, borderRadius: 17,
    backgroundColor: tokens.scheme === 'dark' ? '#192222' : tokens.color.bg1,
    borderWidth: 1, borderColor: tokens.scheme === 'dark' ? '#ffffff12' : tokens.color.line,
  },
  summary: { color: tokens.color.fg1, fontSize: 16, lineHeight: 24 },
  tekst: { flexShrink: 1, minWidth: 0 },
  label: { color: tokens.color.fg3, fontSize: 14, fontWeight: '400' },
  sekunder: { color: tokens.color.fg2, fontSize: 14 },
  meta: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  metaText: { color: tokens.color.fg3, fontSize: 13 },
})
