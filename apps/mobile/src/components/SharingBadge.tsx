import { StyleSheet, Text, View } from "react-native"
import { useStyles, useTheme, type Theme } from "../theme/ThemeContext"
import { sharingLabel, type WhoCanSee } from "../lib/familySharing"

// Hvem-kan-se-hvad paa selve dokumentet, i eksisterende design (samme
// pille som ConnectionPill). Ingen ny menu.
export function SharingBadge({ sharing }: { sharing: WhoCanSee }) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const privat = sharing.visibility === "private" || sharing.recipients.length === 0
  return (
    <View style={styles.root} accessibilityLabel={sharingLabel(sharing)}>
      <View style={[styles.dot, { backgroundColor: privat ? tokens.color.fg3 : tokens.color.accent }]} />
      <Text style={styles.text}>{sharingLabel(sharing)}</Text>
    </View>
  )
}
const makestyles = (tokens: Theme) => StyleSheet.create({
  root: { flexDirection: "row", alignItems: "center", gap: tokens.spacing.xs,
    paddingHorizontal: tokens.spacing.sm, paddingVertical: tokens.spacing.xs,
    borderRadius: tokens.radius.lg, backgroundColor: tokens.color.bg2,
    borderWidth: 1, borderColor: tokens.color.line },
  dot: { width: 7, height: 7, borderRadius: 3.5 },
  text: { color: tokens.color.fg2, fontSize: 12, fontWeight: "600" },
})
