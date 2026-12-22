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
  label, live, open, onToggle, tokens: tokenCount, sekunder,
}: {
  label: string
  live: boolean
  open: boolean
  onToggle: () => void
  tokens?: number
  /** Turens samlede tid (desk: «Arbejdet 12s ›»). Udeladt/0 = intet ur. */
  sekunder?: number | null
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
    <Animated.View style={{ opacity: entre, transform: [{ translateY: entreGlid }] }} testID="turn-header-entre">
    <Pressable
      testID="turn-header"
      accessibilityRole="button"
      accessibilityLabel={`${tekst}, ${open ? 'skjul' : 'vis'} arbejdet`}
      accessibilityState={{ expanded: open }}
      onPress={onToggle}
      style={styles.row}
    >
      {/* Under arbejdet står det animerede logo foran teksten (desk: «◖◗ Arbejder»), og der er INTET at folde ud endnu —
          derfor ingen pil i den fase. Pilen hører til den færdige tur og til runder der kan foldes ud. */}
      {live ? <AnimeretPuls size={15} farve={tokens.color.accent} testID="hoved-puls" /> : null}
      <View style={styles.tekst}>
        {live
          ? <GlidendeTekst text={tekst} aktiv style={styles.label} numberOfLines={1} />
          : <Text style={styles.label} numberOfLines={1}>{tekst}</Text>}
      </View>
      {sekunder != null && sekunder > 0 ? (
        <Text testID="turn-header-tid" style={styles.sekunder}>{formatTid(sekunder)}</Text>
      ) : null}
      {tokenCount != null && tokenCount > 0 ? (
        <View style={styles.meta}>
          <RullendeTokens tokens={tokenCount} farve={tokens.color.fg3} tegnFarve={tokens.color.fg3} />
          <Text style={styles.metaText}>tokens</Text>
        </View>
      ) : null}
      {live ? null : (
        <Animated.View style={{ opacity: caretLight }}>
          {open
            ? <ChevronDown size={18} color={tokens.color.fg3} strokeWidth={1.8} />
            : <ChevronRight size={18} color={tokens.color.fg3} strokeWidth={1.8} />}
        </Animated.View>
      )}
    </Pressable>
    </Animated.View>
  )
})

const makestyles = (tokens: Theme) => StyleSheet.create({
  row: {
    marginHorizontal: tokens.spacing.lg,
    // Ingen streg under hovedet (desk 15/11-2026: hovedet er en LABEL over indholdet, ikke en blok med en streg).
    paddingVertical: 9,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  tekst: { flexShrink: 1, minWidth: 0 },
  label: { color: tokens.color.fg3, fontSize: 14, fontWeight: '400' },
  sekunder: { color: tokens.color.fg3, fontSize: 12 },
  meta: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  metaText: { color: tokens.color.fg3, fontSize: 13 },
})
