import { useEffect, useState } from "react"
import { StyleSheet, Text, View } from "react-native"
import { useStyles, useTheme, type Theme } from "../theme/ThemeContext"
import { fetchWhoCanSee, nextSharingRefresh, sharingLabel, type WhoCanSee } from "../lib/familySharing"
import { useAuth } from "../state/AuthContext"

// Hvem-kan-se-hvad paa selve dokumentet, i eksisterende design (samme
// pille som ConnectionPill). Ingen ny menu.
export function SharingBadge({ sharing, documentId }: { sharing?: WhoCanSee; documentId?: string }) {
  const { config } = useAuth()
  // Hentet status er bundet til praecis dokument + konto/server (config-
  // objektet). Under render vises kun et match, saa dokument B aldrig
  // viser A status, mens B hentes, og fjernede props ikke efterlader
  // gammel status.
  const [hentet, setHentet] = useState<{ config: unknown; documentId: string; value: WhoCanSee | null } | null>(null)
  const [tick, setTick] = useState(0)
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  useEffect(() => {
    if (!config || !documentId || sharing) return
    let alive = true
    const hent = () => { void fetchWhoCanSee(config, documentId)
      .then((v) => { if (alive) setHentet({ config, documentId, value: v }) })
      .catch(() => { if (alive) setHentet({ config, documentId, value: null }) }) }
    hent()
    const id = setInterval(hent, 60000)
    return () => { alive = false; clearInterval(id) }
  }, [config, documentId, sharing])
  const aktuel = sharing ?? (hentet && hentet.config === config && hentet.documentId === documentId ? hentet.value : null)
  useEffect(() => {
    if (!aktuel) return
    const ms = nextSharingRefresh(aktuel)
    if (ms === null) return
    const id = setTimeout(() => setTick((t) => t + 1), Math.min(ms + 50, 2147483647))
    return () => clearTimeout(id)
  }, [aktuel, tick])
  if (!aktuel) return null
  const privat = aktuel.visibility === "private" || aktuel.recipients.length === 0
  return (
    <View style={styles.root} accessibilityLabel={sharingLabel(aktuel)}>
      <View style={[styles.dot, { backgroundColor: privat ? tokens.color.fg3 : tokens.color.accent }]} />
      <Text style={styles.text}>{sharingLabel(aktuel)}</Text>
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
