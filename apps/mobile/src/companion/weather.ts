import { parseBlocks } from '../lib/persistedBlocks'
import type { ChatMessage } from '../lib/types'

export type Forecast = {
  messageId?: string
  simple?: boolean
  city: string
  at: number
  now: number
  feels?: number
  night?: boolean
  humidity?: number
  wind?: number
  description: string
  hours: { night?: boolean; chance?: number; time: string; value: number; description: string }[]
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
    // Avoid parsing large transcripts and data URLs just to find weather.
    // Unicode-escaped JSON can encode tool names, so keep the full parser there.
    const rawBlocks = m.content_json
    if (typeof rawBlocks === 'string' && !rawBlocks.includes('get_weather') && !rawBlocks.includes('\\u')) continue
    const rows = parseBlocks(m)
    if (!rows) continue
    for (let j = rows.length - 1; j >= 0; j--) {
      const use = rows[j]!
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
        // The card can stand in for the work row only when it represents
        // all the work, with a final answer to attach it to.
        const content = rows.filter((b) => b.type !== 'progress')
        const end = content.at(-1)
        const simple =
          content[0] === use &&
          end?.type === 'text' &&
          !!end.text?.trim() &&
          (!use.status || ['done', 'ok', 'success', 'completed'].includes(use.status)) &&
          (content.length === 2 ||
            (content.length === 3 &&
              content[1] === result &&
              (!content[1]?.status || ['done', 'ok', 'success', 'completed'].includes(content[1].status))))
        return {
          simple,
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

// Keep the normal daypart greeting when the reading is old or from a different city.
export function weatherIntro(weather: Forecast | null, now: number, city: string): string | null {
  if (!weather || now - weather.at >= 15 * 60_000 || weather.city.length > 35) return null
  if (city && city.trim().toLowerCase() !== weather.city.toLowerCase()) return null
  const temp = weather.feels ?? weather.now
  if (temp <= 5) {
    const reading = weather.feels != null ? 'Det føles som ' + degrees(temp) : 'Der er ' + degrees(temp)
    return reading + ' i ' + weather.city + '. Tag handsker med, hvis du skal ud.'
  }
  if (
    weather.hours.length >= 2 &&
    weather.hours.some((h) => /regn|byger|rain|drizzle/i.test(h.description))
  ) {
    return 'Der er udsigt til regn i ' + weather.city + '. Skal vi finde et tørt tidspunkt?'
  }
  return null
}
