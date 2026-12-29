import type { ChatMessage } from '../lib/types'
import type { Tilladelse } from '../lib/onboarding'

export type Topic = 'weather' | 'access' | Tilladelse
export type FollowUp = { title: string } & (
  { kind: 'panel'; target: Topic } | { kind: 'draft'; text: string } | { kind: 'dismiss' | 'chat' }
)
const panel = (title: string, target: Topic): FollowUp => ({ title, kind: 'panel', target })
const draft = (title: string, text: string): FollowUp => ({ title, kind: 'draft', text })
export const forecastActions = [panel('Brug min placering', 'lokation'), panel('Vælg by', 'weather')]

// A shortcut can offer a local draft or open an explanation. It cannot
// send a message, request a permission, or start a tool on its own.
export function followUps(messages: ChatMessage[], code: boolean): FollowUp[] {
  const last = messages.at(-1)
  if (last?.role !== 'assistant') return []
  let i = messages.length - 2
  while (i >= 0 && messages[i]?.role !== 'user') i--
  if (i < 0) return []
  const text = String(messages[i]?.content ?? '')
    .trim()
    .slice(0, 512)
  if (code) return [{ kind: 'chat', title: 'Til Chat' }]
  const help = (target: Topic): FollowUp[] => [
    panel('Hjælp mig', target),
    { kind: 'dismiss', title: 'Måske senere' },
  ]
  if (/\b(?:adgang|tilladelse|aktiv[eé]r|hjælp med|slå til)\b/i.test(text)) {
    if (/\b(?:lokation|placering|gps)/i.test(text)) return help('lokation')
    if (/\b(?:mikrofon|dikter)/i.test(text)) return help('mikrofon')
    if (/\bkamera/i.test(text)) return help('kamera')
    if (/\bnotifikation/i.test(text)) return help('push')
    if (/\b(?:tilladelse|adgange)\b/i.test(text)) return help('access')
  }
  if (/\b(?:vejr(?:et|udsigt(?:en)?)?|regn(?:er|vejr)?|temperatur(?:en)?|vind(?:styrke|en)?)\b/i.test(text))
    return forecastActions
  if (/^(?:hvad kan du(?: hjælpe med)?|hjælp|vis mulighederne)[?!. ]*$/i.test(text))
    return [
      panel('Vejret', 'weather'),
      draft('Min mail', 'Hvilke mails skal jeg være opmærksom på?'),
      panel('Hjælp med adgang', 'access'),
    ]
  return []
}
