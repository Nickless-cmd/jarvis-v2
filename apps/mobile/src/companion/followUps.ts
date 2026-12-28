import type { ChatMessage } from '../lib/types'
import type { Tilladelse } from '../lib/onboarding'

export type Topic = 'weather' | 'access' | Tilladelse
export type FollowUp = { title: string } & (
  { kind: 'panel'; target: Topic } | { kind: 'draft'; text: string } | { kind: 'dismiss' | 'chat' }
)
const panel = (title: string, target: Topic): FollowUp => ({ title, kind: 'panel', target })
const draft = (title: string, text: string): FollowUp => ({ title, kind: 'draft', text })
const bikeWeather = 'Hvordan ser vejret ud på cykelturen?'
const bikeLight = 'Hvad var det med forlygten?'
const location = panel('Brug min placering', 'lokation')
export const forecastActions = [location, panel('Vælg by', 'weather')]
const bike = draft('Tjek forlygten', bikeLight)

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
  const answer = String(last.content ?? '').slice(-512)
  if (code)
    return /\b(?:scripting|rundelinjen?)\b/i.test(text) && !/testtrin/i.test(text)
      ? [draft('Vis testeksempel', 'Vis mig testtrinnene.')]
      : [{ kind: 'chat', title: 'Til Chat' }]
  const help = (target: Topic): FollowUp[] => [
    panel('Hjælp mig', target),
    { kind: 'dismiss', title: 'Måske senere' },
  ]
  if (/\b(?:lokation|placering|gps|hvor er jeg)/i.test(text)) return help('lokation')
  if (/\b(?:mikrofon|dikter)/i.test(text)) return help('mikrofon')
  if (/\bkamera/i.test(text)) return help('kamera')
  if (/\bnotifikation/i.test(text)) return help('push')
  if (/\b(?:tilladelse|adgange|hjælp med adgang)/i.test(text) && !/\bapi\b/i.test(text)) return help('access')
  if (/\b(?:vejr|regn(?:er|vejr)?\b|temperatur|vind(?:styrke|en)?\b|koldt\b|tørt\b)/i.test(text)) {
    return /\b(?:cykl|cykel|forlygt)/i.test(text + ' ' + answer)
      ? [draft('Hvad med lygten?', bikeLight), location]
      : forecastActions
  }
  if (/\b(?:e-?mail|mail|rejseplanen)/i.test(text))
    return [draft('Hvilke data?', 'Hvilke data kan vi bruge?'), panel('Giv mig besked', 'push')]
  if (/\b(?:lygte|forlygte|cykel|cykl)/i.test(text)) {
    if (/vejr/i.test(answer) && !/lygte/i.test(text))
      return [draft('Ja, vis vejret', bikeWeather), bike]
    const weather = text === bikeLight || /\b(?:cykel|cykl)/i.test(text + ' ' + answer)
      ? draft('Se vejret', bikeWeather)
      : panel('Se vejret', 'weather')
    return [panel('Vis med kamera', 'kamera'), weather]
  }
  if (/^(?:hvad kan du(?: hjælpe med)?|hjælp|vis mulighederne)[?!. ]*$/i.test(text))
    return [
      panel('Vejret', 'weather'),
      draft('Min mail', 'Hvilke mails skal jeg være opmærksom på?'),
      panel('Hjælp med adgang', 'access'),
    ]
  return []
}

// Retain the previous pair of draft chips only when the user followed one
// verbatim. Never replay a permission prompt or a dismissal from history.
export function previousChoices(messages: ChatMessage[]) {
  const [first, reply, follow, last] = messages.slice(-4)
  if (first?.role !== 'user' || reply?.role !== 'assistant' || !reply.id ||
      follow?.role !== 'user' || last?.role !== 'assistant') return
  const actions = followUps([first, reply], false)
  if (actions.length !== 2 || !actions.every(a => a.kind === 'draft')) return
  if (actions.some(a => a.kind === 'draft' && a.text === follow.content.trim())) {
    return { id: String(reply.id), actions }
  }
}
