import { StyleSheet, Text, View } from 'react-native'
import { Lock } from 'lucide-react-native'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'

/**
 * Code mode er lukket på denne telefon — enheds-reglen (19/9-2026, Codex' fjernstyring).
 *
 * 22/12-2026: vejen ind er nu Remote Control pr. SESSION i desk, ikke en QR. Banneret vises kun når der ingen
 * session er åben (se `lib/kodeLaast`), og siger HVOR man gør det. Parring står stadig som den anden vej:
 * en parret telefon må også oprette nye code-samtaler selv.
 */
export function KodeLaastBanner({ vis }: { vis: boolean }) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  if (!vis) return null
  return (
    <View style={styles.banner} testID="kode-laast" accessibilityRole="alert">
      <Lock size={16} color={tokens.color.warn} strokeWidth={2} />
      <Text style={styles.tekst}>
        Code mode åbner kun sessioner der er delt med telefonen. Slå Remote Control til på sessionen i desk, så dukker den op her. (Vil du oprette nye code-samtaler herfra, tilføjes telefonen under Indstillinger → Konto → Enheder.)
      </Text>
    </View>
  )
}

const makestyles = (tokens: Theme) => StyleSheet.create({
  banner: {
    flexDirection: 'row', alignItems: 'flex-start', gap: tokens.spacing.sm,
    marginHorizontal: tokens.spacing.lg, marginBottom: tokens.spacing.xs,
    paddingHorizontal: tokens.spacing.md, paddingVertical: 10,
    borderRadius: 12, borderWidth: 1, borderColor: tokens.color.warn + '66',
    backgroundColor: tokens.color.warn + '14',
  },
  tekst: { color: tokens.color.fg1, fontSize: 13, lineHeight: 19, flex: 1 },
})
