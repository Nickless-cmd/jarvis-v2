import { useMemo } from 'react'
import { StyleSheet, Text, View } from 'react-native'
import { greetingFor } from '../lib/greeting'
import { PresenceDot } from './PresenceDot'
import type { Presence } from '../lib/companionClient'
import { tokens } from '../theme/tokens'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'

/**
 * Tom-session-skærm: tids-bevidst greeting + presence-ring tonet efter
 * tidspunkt (spejlet fra jarvis-desk GreetingHero). Vises når chatten er tom
 * — dvs. ved opstart/ny samtale — og forsvinder så snart der er beskeder.
 *
 * Companion — paritet hvor det er relevant, ikke 1:1 (Jarvis' bekymring 27/12-2026, Bjørns ja samme dag; demo jarvis-companion-v1.html,
 * SHA256 e901cc12…): venstrestillet hilsen med luft og demoens mint
 * #84ecd0 i stedet for centreret dashboard-ro. Kun ægte data vises —
 * hilsen efter lokal tid og presence fra serveren, intet opdigtet vejr
 * eller aftaler.
 */
export function GreetingHero({ userName, presence }: {
  userName: string
  /** Livstegn. Dette er stedet Jarvis mente med «man skal kunne mærke at han
      er her» — den tomme skærm er dér man ellers møder et input-felt der venter. */
  presence?: Presence
}) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  // Hilsen-random afklaret (Jarvis 27/12-2026): ikke ny ved hvert mount.
  // Deterministisk seed pr. dag + tidsbucket — samme hilsen ved genåbning
  // samme aften, variation fra dag til dag. Charmant uden at forvirre.
  const g = useMemo(() => {
    const now = new Date()
    const seed = Math.floor(now.getTime() / 86400000) * 8 + Math.floor(now.getHours() / 4)
    return greetingFor(now, seed)
  }, [])

  return (
    <View style={styles.root} testID="greeting-hero">
      <View style={[styles.ring, { borderColor: '#84ecd0' }]}>
        <Text style={styles.glyph}>{g.glyph}</Text>
      </View>
      <Text style={styles.hello}>
        {g.hello}, {userName}
      </Text>
      <Text style={styles.line}>{g.line}</Text>
      {presence ? (
        <View style={styles.presence}>
          <PresenceDot presence={presence} />
        </View>
      ) : null}
    </View>
  )
}

const makestyles = (tokens: Theme) => StyleSheet.create({
  presence: { marginTop: tokens.spacing.sm },
  root: {
    flex: 1,
    alignItems: 'flex-start',
    justifyContent: 'center',
    paddingHorizontal: tokens.spacing.xl,
    gap: tokens.spacing.md
  },
  ring: {
    width: 64,
    height: 64,
    borderRadius: 32,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: tokens.spacing.sm
  },
  glyph: {
    fontSize: 30
  },
  hello: {
    color: tokens.color.fg1,
    fontSize: 28,
    fontWeight: '700',
    textAlign: 'left'
  },
  line: {
    color: tokens.color.fg3,
    fontSize: 16,
    lineHeight: 23,
    textAlign: 'left'
  }
})
