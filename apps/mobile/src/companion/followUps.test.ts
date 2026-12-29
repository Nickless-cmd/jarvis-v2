import type { ChatMessage } from '../lib/types'
import { followUps } from './followUps'

function dialogue(question: string, answer = 'OK'): ChatMessage[] {
  return [
    { role: 'user', content: question },
    { role: 'assistant', content: answer },
  ] as ChatMessage[]
}
const labels = (pair: ChatMessage[], code = false) => followUps(pair, code).map((x) => x.title)
it('keeps follow-ups tied to the current exchange', () => {
  expect(labels(dialogue('Jeg cykler til Tved', 'Vil du have vejret med?'))).toEqual([])
  expect(labels(dialogue('Hvad skrev de i mailen om deres API?'))).toEqual([])
  expect(labels(dialogue('Hjælp med kamera'))).toEqual(['Hjælp mig', 'Måske senere'])
  expect(labels([...dialogue('Hjælp med kamera'), ...dialogue('Beregn den samlede pris')])).toEqual([])
  expect(labels(dialogue('Hvad er vinduet lavet af?'))).toEqual([])
  expect(labels(dialogue('Hvordan er vejret på cykelturen?'))).toEqual(['Brug min placering', 'Vælg by'])
  expect(labels(dialogue('Vis mig rundelinjen med scripting.'), true)).toEqual(['Til Chat'])
})
