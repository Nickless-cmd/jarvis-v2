import { useState } from 'react'
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'

export type NewWorkMode = 'cowork'

export interface NewWorkTaskDraft {
  instruction: string
  project: string
  branch: string
  mode: NewWorkMode
}

export function buildNewWorkTaskPrompt(draft: NewWorkTaskDraft): string {
  const lines = [
    'Start this as a mobile-created Jarvis Work task.',
    `Mode: ${draft.mode}`,
    draft.project.trim() ? `Project: ${draft.project.trim()}` : '',
    draft.branch.trim() ? `Branch: ${draft.branch.trim()}` : '',
    '',
    draft.instruction.trim()
  ].filter((line) => line !== '')
  return lines.join('\n')
}

export function NewWorkTaskSheet({
  busy,
  onSubmit
}: {
  busy?: boolean
  onSubmit: (next: { prompt: string; mode: NewWorkMode }) => void
}) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const mode = 'cowork'
  const [project, setProject] = useState('')
  const [branch, setBranch] = useState('')
  const [instruction, setInstruction] = useState('')
  const canSubmit = instruction.trim().length > 0 && !busy

  const submit = () => {
    if (!canSubmit) return
    onSubmit({
      mode,
      prompt: buildNewWorkTaskPrompt({ instruction, project, branch, mode })
    })
  }

  return (
    <View style={styles.card}>
      <Text style={styles.title}>Ny opgave</Text>
      <Text style={styles.hint}>
        Start en selvstændig opgave her. Til Code skal du slå Remote Control til i Desk og åbne den delte samtale under Code på telefonen.
      </Text>
      <TextInput
        editable={!busy}
        testID="new-work-project"
        value={project}
        onChangeText={setProject}
        placeholder="Projektsti (valgfri)"
        placeholderTextColor={tokens.color.fg3}
        autoCapitalize="none"
        style={styles.input}
      />
      <TextInput
        editable={!busy}
        testID="new-work-branch"
        value={branch}
        onChangeText={setBranch}
        placeholder="Branch (valgfri)"
        placeholderTextColor={tokens.color.fg3}
        autoCapitalize="none"
        style={styles.input}
      />
      <TextInput
        editable={!busy}
        testID="new-work-instruction"
        value={instruction}
        onChangeText={setInstruction}
        placeholder="Hvad skal Jarvis arbejde på?"
        placeholderTextColor={tokens.color.fg3}
        multiline
        style={[styles.input, styles.textarea]}
      />
      <Pressable
        testID="new-work-submit"
        accessibilityRole="button"
        accessibilityState={{ disabled: !canSubmit }}
        disabled={!canSubmit}
        onPress={submit}
        style={[styles.submit, !canSubmit && styles.submitOff]}
      >
        <Text style={styles.submitText}>{busy ? 'Starter…' : 'Start opgave'}</Text>
      </Pressable>
    </View>
  )
}

const makestyles = (tokens: Theme) => StyleSheet.create({
  card: {
    backgroundColor: tokens.color.bg1,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    borderColor: tokens.color.line,
    padding: tokens.spacing.lg,
    gap: tokens.spacing.md
  },
  title: { color: tokens.color.fg1, fontSize: 17, fontWeight: '700' },
  hint: { color: tokens.color.fg2, lineHeight: 21, fontSize: 14 },
  input: {
    color: tokens.color.fg1,
    backgroundColor: tokens.color.bg2,
    borderRadius: tokens.radius.md,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.sm,
    fontSize: 15
  },
  textarea: { minHeight: 110, textAlignVertical: 'top' },
  submit: {
    minHeight: 46,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.accent
  },
  submitOff: { opacity: 0.45 },
  submitText: { color: tokens.color.bg0, fontWeight: '700' }
})
