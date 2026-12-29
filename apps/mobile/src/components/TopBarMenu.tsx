import { Modal, Pressable, StyleSheet, Text, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { ArrowLeftRight, Activity, Check, Globe, Minimize2, RefreshCw } from 'lucide-react-native'
import { VISNINGER, VISNING_NAVN, type Visning } from '../lib/visning'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { useI18n } from '../i18n/I18nContext'

/**
 * Menuen bag de tre prikker i headerens højre felt.
 *
 * ## Hvorfor opdatér flyttede herind
 *
 * Den sad som sit eget ikon øverst til højre og var appens mest fremtrædende
 * knap — men den er også den man trykker sjældnest. Bjørn bad om at bytte:
 * «refresh ikonet laves om til en 3-prikket menu og refresh flyttes ind
 * under den». En knap får plads efter hvor tit den bruges, ikke efter hvor
 * tidligt den blev bygget.
 *
 * ## Hvorfor komprimér står her og ikke ved ringen
 *
 * Ringen ved siden af siger at samtalen nærmer sig en komprimering. Det er
 * den ENESTE handling den advarsel inviterer til — en advarsel uden en
 * udvej er bare uro. Men den skal heller ikke kunne rammes ved et uheld,
 * så den ligger et tryk inde.
 */
export function TopBarMenu({
  aaben, onClose, onSync, onCompact, onTilbageTilChat, onJobs, kodeTilstand, visning, onVisning,
  onBrowser,
}: {
  aaben: boolean
  onClose: () => void
  onSync: () => void
  /** Den delte browser (owner-only server-side). Udeladt = intet punkt. */
  onBrowser?: () => void
  onCompact?: () => void
  onTilbageTilChat?: () => void
  /** Baggrundsjobs. Kun i code-fladen — se punktet nedenfor. */
  onJobs?: () => void
  kodeTilstand?: boolean
  /**
   * Samtalens visning — Claude Desktops «Transcript view» (cc-desktop-chatview
   * §1): tre radio-punkter; et skift gælder KUN denne samtale. Udeladt = ingen
   * sektion (der er ingen samtale at vise).
   */
  visning?: Visning
  onVisning?: (v: Visning) => void
}) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const { t } = useI18n()
  // MÅLT paa telefonen 12/9-2026: et fast tal her lagde menuen hen OVER det
  // felt der aabnede den. Statuslinjens hoejde er enhedsafhaengig, saa toppen
  // regnes ud fra insettet plus bjaelkens egen hoejde (40 dp cirkel + 2x6 dp)
  // frem for at blive gaettet.
  const insets = useSafeAreaInsets()
  return (
    <Modal transparent visible={aaben} animationType="fade" onRequestClose={onClose}>
      <Pressable style={[styles.scrim, { paddingTop: insets.top + 58 }]} onPress={onClose}>
        <Pressable style={styles.ark} onPress={(e) => e.stopPropagation()}>
          <Punkt
            navn={t('topbar.refresh')}
            ikon={<RefreshCw size={17} color={tokens.color.fg2} strokeWidth={1.9} />}
            onPress={() => { onSync(); onClose() }}
          />
          {onBrowser ? (
            <Punkt
              navn="Delt browser"
              ikon={<Globe size={17} color={tokens.color.fg2} strokeWidth={1.9} />}
              onPress={() => { onBrowser(); onClose() }}
            />
          ) : null}
          {onCompact ? (
            <Punkt
              navn={t('topbar.compactContext')}
              ikon={<Minimize2 size={17} color={tokens.color.fg2} strokeWidth={1.9} />}
              onPress={() => { onCompact(); onClose() }}
            />
          ) : null}
          {kodeTilstand && onJobs ? (
            // Kun i code. Det man vil vide om koerende jobs, vil man vide mens
            // man arbejder - i en samtale er det et punkt man aldrig trykker.
            <Punkt
              navn={t('topbar.backgroundJobs')}
              ikon={<Activity size={17} color={tokens.color.fg2} strokeWidth={1.9} />}
              onPress={() => { onJobs(); onClose() }}
            />
          ) : null}
          {kodeTilstand && onTilbageTilChat ? (
            <Punkt
              navn={t('topbar.backToChat')}
              ikon={<ArrowLeftRight size={17} color={tokens.color.fg2} strokeWidth={1.9} />}
              onPress={() => { onTilbageTilChat(); onClose() }}
            />
          ) : null}
          {visning && onVisning ? (
            <View style={styles.sektion} accessibilityRole="radiogroup" accessibilityLabel="Visning">
              <Text style={styles.sektionTitel}>Visning</Text>
              {VISNINGER.map((v) => (
                <Pressable
                  key={v}
                  testID={`visning-${v}`}
                  accessibilityRole="radio"
                  accessibilityState={{ checked: v === visning }}
                  accessibilityLabel={VISNING_NAVN[v]}
                  onPress={() => { onVisning(v); onClose() }}
                  style={({ pressed }) => [styles.punkt, pressed ? styles.trykket : null]}
                >
                  <View style={styles.check}>{v === visning ? <Check size={16} color={tokens.color.accent} strokeWidth={2.2} /> : null}</View>
                  <Text style={styles.punktTekst}>{VISNING_NAVN[v]}</Text>
                </Pressable>
              ))}
            </View>
          ) : null}
        </Pressable>
      </Pressable>
    </Modal>
  )
}

function Punkt({ navn, ikon, onPress }: { navn: string; ikon: React.ReactNode; onPress: () => void }) {
  const styles = useStyles(makestyles)
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={navn}
      onPress={onPress}
      style={({ pressed }) => [styles.punkt, pressed ? styles.trykket : null]}
    >
      {ikon}
      <Text style={styles.punktTekst}>{navn}</Text>
    </Pressable>
  )
}

const makestyles = (tokens: Theme) => StyleSheet.create({
  // Menuen lander under det felt den kom fra, ikke midt paa skaermen: oejet
  // skal kunne se hvad der aabnede den.
  scrim: { flex: 1, backgroundColor: 'rgba(0,0,0,0.25)', alignItems: 'flex-end', paddingRight: 14 },
  ark: {
    minWidth: 210,
    backgroundColor: tokens.color.bgFloat,
    borderRadius: 14,
    paddingVertical: 6,
    ...tokens.elevation,
  },
  punkt: {
    flexDirection: 'row', alignItems: 'center', gap: tokens.spacing.sm,
    paddingVertical: 12, paddingHorizontal: 14,
  },
  punktTekst: { color: tokens.color.fg1, fontSize: 15 },
  trykket: { opacity: 0.6 },
  sektion: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: tokens.color.line, marginTop: 4, paddingTop: 4 },
  sektionTitel: { color: tokens.color.fg3, fontSize: 12, paddingHorizontal: 14, paddingTop: 8, paddingBottom: 2, letterSpacing: 0.3 },
  check: { width: 17, alignItems: 'center' },
})
