import { useState } from 'react'
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native'
import { formatRelativeTime } from '../lib/relativeDate'
import { tokens } from '../theme/tokens'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import type { McRun } from '../lib/mcTypes'
import { erAktiv, menneskeTilstand } from '../lib/arbejdeTilstand'

/**
 * Kilden aflæses af run-id-præfikset.
 *
 * `visible_runs` har ingen `source`-kolonne — speccen antog en. Præfikset er
 * den eneste bærende skelnen der findes i dag, og den er dokumenteret her frem
 * for skjult i en formatteringsfunktion.
 */
export type RunSource = 'snak' | 'autonom' | 'agent'

export function sourceOf(run: McRun): RunSource {
  const id = run.run_id ?? ''
  if (id.startsWith('autonomous-')) return 'autonom'
  if (id.startsWith('visible-')) return 'snak'
  return 'agent'
}

const SOURCE_LABEL: Record<RunSource, string> = {
  snak: 'Chat',
  autonom: 'Autonom',
  agent: 'Agent'
}

/**
 * Statusfarven TAGER temaet frem for at læse den statiske palet.
 *
 * En hjælpefunktion kan ikke bruge hooks — den kaldes også uden for en render.
 * Læste den i stedet den importerede `tokens`, ville status-prikkerne blive
 * siddende i mørkt tema med den oprindelige grønne, uanset hvad brugeren har
 * valgt. Så temaet kommer ind ad døren i stedet.
 */
export function statusColor(status: string, t: Theme = tokens as unknown as Theme): string {
  if (status === 'running' || status === 'active') return t.color.accent
  if (status === 'failed' || status === 'error') return t.color.error
  if (status === 'cancelled' || status === 'interrupted') return t.color.warn
  return t.color.fg3
}

/** Aktiv-vurderingen bor i lib/arbejdeTilstand sammen med grupperingen,
    så kort og liste aldrig er uenige om hvad der kører. */
export const isActive = erAktiv

export function runLabel(status: string) {
  const labels: Record<string, string> = {
    completed: 'Afsluttet', succeeded: 'Afsluttet', failed: 'Fejlede', error: 'Fejl',
    interrupted: 'Afbrudt', cancelled: 'Annulleret', running: 'Arbejder', active: 'Arbejder',
    pending: 'Venter', queued: 'I kø', waiting: 'Venter',
  }
  return labels[status] || status || 'Status ukendt'
}

function previewText(text: string) {
  return text.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/\*\*|__|`/g, '').replace(/^#{1,6}\s+/gm, '').replace(/\s+/g, ' ').trim()
}

interface Props {
  run: McRun
  now?: Date
  busy?: boolean
  /** En ventende godkendelse blokerer dette run. Viden fra godkendelserne,
      ikke fra runnet selv — runnet har intet felt der siger det. */
  venterPaaDig?: boolean
  onSteer?: (run: McRun, content: string) => void
  /** Aabner opgave-traaden (R6). Uden den foerer et tryk ingen steder hen. */
  onOpen?: (run: McRun) => void
  onCancel?: (run: McRun) => void
}

/**
 * Ét opgavekort, der taler menneske først.
 *
 * Rækkefølgen er hele designet: hvad arbejdet er (titlen), hvordan det
 * står til og hvad næste handling er — og først derefter teknikken
 * (kilde, model, alder) som en dæmpet fodlinje. Før stod kilde og model
 * øverst og den rå engelske status nederst, så man skulle oversætte
 * maskinen før man vidste om noget krævede én.
 *
 * Der findes ingen titel-kolonne på et run, så `text_preview` ER titlen.
 * Tilstand og næste handling aflæses i lib/arbejdeTilstand af felter
 * der findes; intet opfindes her.
 */
export function WorkTaskCard({ run, now, busy, venterPaaDig, onSteer, onCancel, onOpen }: Props) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const [steering, setSteering] = useState(false)
  const [steerText, setSteerText] = useState('')
  const source = sourceOf(run)
  const model = (run.model ?? '').trim()
  const preview = previewText(run.text_preview || run.error || '')
  const active = isActive(run)
  const { tilstand, naeste } = menneskeTilstand(run, venterPaaDig)
  const teknik = [SOURCE_LABEL[source], model, formatRelativeTime(run.started_at, now ?? new Date())]
    .filter(Boolean)
    .join(' · ')
  const canSteer = active && Boolean(onSteer)
  const canCancel = active && Boolean(onCancel)
  const submitSteer = () => {
    const text = steerText.trim()
    if (!text || !onSteer) return
    onSteer(run, text)
    setSteerText('')
    setSteering(false)
  }
  return (
    <View
      style={styles.card}
      accessibilityRole="summary"
      accessibilityLabel={`${tilstand}: ${preview || 'Ingen opsummering endnu.'}`}
    >
      {/* Hovedet aabner traaden (R6). Steer-feltet og knapperne nedenfor
          bliver siddende — man skal kunne styre uden at dykke ned. */}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="Åbn opgave-tråden"
        disabled={!onOpen}
        onPress={() => onOpen?.(run)}
      >
        <Text style={styles.titel} numberOfLines={2}>
          {preview || 'Ingen opsummering endnu.'}
        </Text>
        <View style={styles.tilstandRaekke}>
          <View style={[styles.dot, { backgroundColor: statusColor(run.status, tokens) }]} testID="status-dot" />
          <Text style={styles.tilstand}>{tilstand}</Text>
        </View>
        <Text style={styles.naeste}>{naeste}</Text>
      </Pressable>
      {/* Teknikken er sekundær: kilde, model og alder i én dæmpet linje
          nederst, hvor den kan findes uden at stå i vejen. */}
      <Text style={styles.teknik} numberOfLines={1}>
        {teknik}
      </Text>
      {canSteer || canCancel ? (
        <View style={styles.actions}>
          {canSteer ? (
            <Pressable
              accessibilityRole="button"
              disabled={busy}
              onPress={() => setSteering((v) => !v)}
              style={styles.action}
            >
              <Text style={styles.actionText}>Styr</Text>
            </Pressable>
          ) : null}
          {canCancel ? (
            <Pressable
              accessibilityRole="button"
              disabled={busy}
              onPress={() => onCancel?.(run)}
              style={styles.action}
            >
              <Text style={styles.actionText}>Stop</Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}
      {steering ? (
        <View style={styles.steerBox}>
          <TextInput
            testID="work-steer-input"
            value={steerText}
            onChangeText={setSteerText}
            placeholder="Giv en ny instruks"
            placeholderTextColor={tokens.color.fg3}
            style={styles.steerInput}
          />
          <Pressable
            accessibilityRole="button"
            disabled={!steerText.trim() || busy}
            onPress={submitSteer}
            style={[styles.sendSteer, (!steerText.trim() || busy) && styles.disabled]}
          >
            <Text style={styles.sendSteerText}>Send</Text>
          </Pressable>
        </View>
      ) : null}
    </View>
  )
}

const makestyles = (tokens: Theme) => StyleSheet.create({
  card: {
    backgroundColor: tokens.color.bg1,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    borderColor: tokens.color.line,
    padding: tokens.spacing.md,
    gap: 6
  },
  titel: { color: tokens.color.fg1, fontSize: 15, fontWeight: '600', lineHeight: 20 },
  tilstandRaekke: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: tokens.spacing.sm,
    marginTop: tokens.spacing.xs
  },
  dot: { width: 8, height: 8, borderRadius: 4 },
  tilstand: { color: tokens.color.fg1, fontSize: 13, fontWeight: '600' },
  naeste: { color: tokens.color.fg2, fontSize: 13, lineHeight: 18, marginTop: 2 },
  teknik: { color: tokens.color.fg3, fontSize: 11 },
  actions: {
    flexDirection: 'row',
    gap: tokens.spacing.sm,
    marginTop: tokens.spacing.xs
  },
  action: {
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: 7,
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.bg2
  },
  actionText: { color: tokens.color.fg1, fontWeight: '700', fontSize: 13 },
  steerBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: tokens.spacing.sm,
    backgroundColor: tokens.color.bg2,
    borderRadius: tokens.radius.md,
    padding: tokens.spacing.xs
  },
  steerInput: {
    flex: 1,
    color: tokens.color.fg1,
    paddingHorizontal: tokens.spacing.sm,
    paddingVertical: 6
  },
  sendSteer: {
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: 7,
    borderRadius: tokens.radius.sm,
    backgroundColor: tokens.color.accent
  },
  sendSteerText: { color: tokens.color.bg0, fontWeight: '700' },
  disabled: { opacity: 0.5 }
})
