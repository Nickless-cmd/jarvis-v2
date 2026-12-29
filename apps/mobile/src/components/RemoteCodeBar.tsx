import { useState } from 'react'
import { Pressable, Text, View } from 'react-native'
import { Check, ChevronDown, Monitor, RefreshCw } from 'lucide-react-native'
import { Sheet } from '../companion/Sheet'
import { ActionRow } from '../companion/CompanionStage'
import { useTheme } from '../theme/ThemeContext'
import type { ChatSession } from '../lib/types'

export function RemoteCodeBar({ rows, id, failed, revoked, refresh, select }: {
  rows: ChatSession[]
  id: string | null
  failed: boolean
  revoked: boolean
  refresh: () => void
  select: (id: string) => void
}) {
  const [open, setOpen] = useState(false)
  const { color } = useTheme()
  const current = rows.find(row => row.id === id)
  const title = id ? current?.title || 'Kode-session' : revoked ? 'Ikke længere delt' :
    rows.length ? 'Vælg en delt samtale' : 'Remote Control'
  const detail = failed ? 'Kunne ikke opdatere fra Desk. Prøv igen.' :
    id ? ['Desk', current?.workspace_root].filter(Boolean).join(' · ') :
    rows.length ? 'Åbn en samtale fra Desk' : 'Slå Remote Control til på en Code-samtale i Jarvis Desk. Den åbner her automatisk.'
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', marginHorizontal: 16, paddingVertical: 5, borderBottomWidth: 1, borderColor: color.glassLine }}>
      <Pressable accessibilityRole="button" onPress={() => rows.length ? setOpen(true) : refresh()}
        style={{ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 44 }}>
        <Monitor color={color.accentText} size={19} />
        <View style={{ flex: 1 }}>
          <Text numberOfLines={1} style={{ color: color.fg1, fontWeight: '600' }}>{title}</Text>
          <Text numberOfLines={id ? 1 : 4} style={{ color: failed ? color.warn : color.fg2, fontSize: 13 }}>{detail}</Text>
        </View>
        {!!rows.length && <ChevronDown color={color.fg2} size={17} />}
      </Pressable>
      <Pressable accessibilityRole="button" accessibilityLabel="Opdater fra Desk" onPress={refresh} style={{ padding: 13 }}>
        <RefreshCw color={color.fg2} size={17} />
      </Pressable>
      {open && <Sheet title="Delte samtaler" eyebrow="Jarvis Desk" close={() => setOpen(false)}>
        {rows.map(row => <ActionRow key={row.id} divider icon={row.id === id ? Check : Monitor}
          title={row.title || 'Kode-session'} detail={row.workspace_root || 'Remote Control'}
          action={() => { setOpen(false); select(row.id) }} />)}
      </Sheet>}
    </View>
  )
}
