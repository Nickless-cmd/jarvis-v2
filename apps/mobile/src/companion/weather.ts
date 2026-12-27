import { parseBlocks } from '../lib/persistedBlocks'
import type { ChatMessage } from '../lib/types'

export type Forecast = {
  messageId?: string
  city: string
  at: number
  now: number
  feels?: number
  description: string
  hours: { time: string; value: number; description: string }[]
}

const valid = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x)
export const degrees = (c: number) => c.toFixed(1).replace('.', ',') + '°'

// Only a successful tool result in the current conversation. Never infer
// a city or a reading from the assistant's prose, and never query the GPS.
export function latestWeather(messages: ChatMessage[], now: number): Forecast | null {
  for (let i = messages.length - 1; i >= Math.max(0, messages.length - 40); i--) {
    const m = messages[i]!
    if (m.role !== 'assistant') continue
    const at = Date.parse(m.created_at)
    if (!valid(at) || at > now || now - at >= 3600000) continue
    const rows = parseBlocks(m) ?? []
    for (const use of [...rows].reverse()) {
      if (use.type !== 'tool_use' || use.name !== 'get_weather' || use.status === 'error') continue
      const result = use.id && rows.find((b) => b.type === 'tool_result' && b.tool_use_id === use.id)
      if (result && result.status === 'error') continue
      const raw = use.result ?? (result && (result.result ?? result.content ?? result.text))
      try {
        const d = typeof raw === 'string' ? JSON.parse(raw) : raw
        if (
          d?.status !== 'ok' ||
          typeof d.city !== 'string' ||
          !d.city.trim() ||
          (d.units && d.units !== 'metric') ||
          !valid(d.temp_c)
        )
          continue
        const hourly: unknown[] = Array.isArray(d.hourly) ? d.hourly : Array.isArray(d.today) ? d.today : []
        const hours = hourly
          .flatMap((row) => {
            const point = row as { time?: string; temp_c?: number; description?: string }
            const hour = typeof point?.time === 'string' && point.time.match(/[T ]([01]\d|2[0-3]):/)
            if (!hour || !valid(point.temp_c)) return []
            return [{ time: hour[1]!, value: point.temp_c, description: String(point.description ?? '') }]
          })
          .slice(0, 4)
        return {
          at,
          messageId: String(m.id),
          city: d.city.split(',')[0].trim(),
          now: d.temp_c,
          feels: valid(d.feels_like_c) ? d.feels_like_c : undefined,
          description: typeof d.description === 'string' ? d.description : '',
          hours,
        }
      } catch {
        /* malformed or clipped result */
      }
    }
  }
  return null
}
