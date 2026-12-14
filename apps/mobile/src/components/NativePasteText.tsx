import { useEffect, useRef, useState } from 'react'
import { Pressable, Text, View, type StyleProp, type TextStyle } from 'react-native'
import type { ApiConfig } from '../lib/types'
import { nativePasteStore } from '../lib/nativePasteDisk'
import { getNativePaste } from '../lib/nativePasteApi'
const REFERENCE = /\[paste:([A-Za-z0-9_-]+)\s+\+(\d+)\s+linjer\]/g
function Paste({ id, lines, config, style }: { id: string; lines: string; config: ApiConfig | null; style: StyleProp<TextStyle> }) {
  const [text, setText] = useState<string | null>(null), [open, setOpen] = useState(false), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const epoch = useRef(0)
  useEffect(() => { epoch.current++; setText(null); setOpen(false); setError(''); setBusy(false); return () => { epoch.current++ } }, [id, config?.authToken, config?.apiBaseUrl, config?.localUserId])
  async function toggle() {
    if (busy) return
    if (open) { setOpen(false); return }
    if (text !== null) { setOpen(true); return }
    if (!config) { setError('Log ind for at læse indsat tekst'); return }
    const generation = epoch.current; setBusy(true); setError('')
    try {
      const value = config.localUserId
        ? await (await nativePasteStore(config)).resolve(id, () => getNativePaste(config, id))
        : await getNativePaste(config, id)
      if (epoch.current === generation) { setText(value); setOpen(true) }
    } catch { if (epoch.current === generation) setError('Indsat tekst er utilgængelig. Prøv igen når forbindelsen er klar.') }
    finally { if (epoch.current === generation) setBusy(false) }
  }
  return <View>
    <Pressable accessibilityRole="button" accessibilityLabel={`Indsat tekst, ${lines} linjer`} accessibilityState={{ expanded: open, busy }} onPress={() => { void toggle() }}>
      <Text style={style}>{busy ? 'Henter indsat tekst…' : `${open ? '▾' : '▸'} Indsat tekst · ${lines} linjer`}</Text>
    </Pressable>
    {error ? <Text accessibilityRole="alert" style={style}>{error}</Text> : null}
    {open ? <Text selectable style={style}>{text}</Text> : null}
  </View>
}
export function NativePasteText({ text, config, style }: { text: string; config: ApiConfig | null; style: StyleProp<TextStyle> }) {
  const parts: React.ReactNode[] = []; let offset = 0
  for (const match of text.matchAll(REFERENCE)) {
    if (match.index! > offset) parts.push(<Text key={'text-' + offset} selectable style={style}>{text.slice(offset, match.index)}</Text>)
    parts.push(<Paste key={match.index} id={match[1]!} lines={match[2]!} config={config} style={style} />)
    offset = match.index! + match[0].length
  }
  if (!parts.length) return <Text selectable style={style}>{text}</Text>
  if (offset < text.length) parts.push(<Text key={'text-' + offset} selectable style={style}>{text.slice(offset)}</Text>)
  return <View>{parts}</View>
}
