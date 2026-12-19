import { useState } from 'react'
import { Pressable, Text, View } from 'react-native'
import { apiFetch } from '../lib/apiClient'
import type { ApiConfig } from '../lib/types'
import { useTheme } from '../theme/ThemeContext'

type SurfaceIdentity = { surface_id: string; revision: number }

export function SurfaceIdentities({ config, sessionId, runId }: {
  config: ApiConfig; sessionId: string; runId: string
}) {
  const theme = useTheme()
  const [loading, setLoading] = useState(false)
  const [disclosure, setDisclosure] = useState<{
    config: ApiConfig; sessionId: string; runId: string; surfaces: SurfaceIdentity[]; error: boolean
  } | null>(null)
  const current = disclosure?.config === config && disclosure.sessionId === sessionId && disclosure.runId === runId
    ? disclosure : null

  async function toggle() {
    if (current) {
      setDisclosure(null)
      return
    }
    if (loading) return
    setLoading(true)
    const scope = { config, sessionId, runId }
    try {
      const response = await apiFetch<{ surfaces: SurfaceIdentity[] }>(config,
        `/chat/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(runId)}/surface-identities`,
        { method: 'POST' })
      setDisclosure({ ...scope, surfaces: response.surfaces, error: false })
    } catch {
      setDisclosure({ ...scope, surfaces: [], error: true })
    } finally {
      setLoading(false)
    }
  }

  return <View>
    <Pressable accessibilityRole="button" disabled={loading} accessibilityState={{ expanded: !!current, disabled: loading }} onPress={() => void toggle()}>
      <Text style={{ color: theme.color.fg2 }}>{current ? 'Skjul flade-ID’er' : 'Vis flade-ID’er'}</Text>
    </Pressable>
    {current && <View accessibilityLiveRegion="polite">
      {current.error || current.surfaces.length === 0
        ? <Text style={{ color: theme.color.fg2 }}>{current.error ? 'Flade-ID’er er ikke tilgængelige.' : 'Ingen verificerede flade-ID’er er tilgængelige.'}</Text>
        : current.surfaces.map(surface => <Text style={{ color: theme.color.fg2 }} key={surface.surface_id} selectable>
          Flade {surface.surface_id}, revision {surface.revision}
        </Text>)}
    </View>}
  </View>
}
