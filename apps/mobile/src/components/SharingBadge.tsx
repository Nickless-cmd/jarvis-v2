import { useEffect, useState } from "react"
import { StyleSheet, Text, View } from "react-native"
import { useStyles, useTheme, type Theme } from "../theme/ThemeContext"
import { fetchWhoCanSee, nextSharingRefresh, sharingLabel, type WhoCanSee } from "../lib/familySharing"
import { useAuth } from "../state/AuthContext"

// Hvem-kan-se-hvad paa selve dokumentet, i eksisterende design (samme
// pille som ConnectionPill). Ingen ny menu.
export function SharingBadge({ sharing, documentId }: { sharing?: WhoCanSee; documentId?: string }) {
  const { config } = useAuth()
  const [hentet, setHentet] = useState<WhoCanSee | null>(sharing ?? null)
  const [tick, setTick] = useState(0)
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  useEffect(() => { if (sharing) setHentet(sharing) }, [sharing])
  useEffect(() => {
    if (!config || !documentId) return
    let alive = true
    const hent = () => { void fetchWhoCanSee(config, documentId)
      .then((s) => { if (alive) setHentet(s) }).catch(() => { if (alive) setHentet(null) }) }
    hent()
    const id = setInterval(hent, 60000)
    return () => { alive = false; clearInterval(id) }
  }, [config, documentId])
  useEffect(() => {
    if (!hentet) return
    const ms = nextSharingRefresh(hentet)
    if (ms === null) return
    const id = setTimeout(() => setTick((t) => t + 1), Math.min(ms + 50, 2147483647))
    return () => clearTimeout(id)
  }, [hentet, tick])
  if (!hentet) return null
  sharing = hentet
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
