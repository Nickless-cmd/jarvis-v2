import type { ChatMessage } from '../lib/types'
import { followUps, previousChoices } from './followUps'

function dialogue(question: string, answer = 'OK'): ChatMessage[] {
  return [
    { role: 'user', content: question },
    { role: 'assistant', content: answer },
  ] as ChatMessage[]
}
const labels = (pair: ChatMessage[], code = false) => followUps(pair, code).map((x) => x.title)
it('keeps follow-ups tied to the current exchange', () => {
  expect(labels(dialogue('Jeg cykler til Tved', 'Vil du have vejret med?'))).toEqual([
    'Ja, vis vejret',
    'Tjek forlygten',
  ])
  expect(labels(dialogue('Hvordan virker forlygten?'))).toEqual(['Vis med kamera', 'Se vejret'])
  expect(labels(dialogue('Hvad skrev de i mailen om deres API?'))).toEqual(['Hvilke data?', 'Giv mig besked'])
  expect(labels(dialogue('Hjælp med kamera'))).toEqual(['Hjælp mig', 'Måske senere'])
  expect(labels([...dialogue('Hjælp med kamera'), ...dialogue('Beregn den samlede pris')])).toEqual([])
  expect(labels(dialogue('Hvad er vinduet lavet af?'))).toEqual([])
  expect(labels(dialogue('Vis mig rundelinjen med scripting.', 'To kommandoer'), true)).toEqual([
    'Vis testeksempel',
  ])
  expect(labels(dialogue('Vis mig testtrinnene.', 'Her er de.'), true)).toEqual(['Til Chat'])
})

it('bevarer kun det seneste, fulgte kladdevalg i den oprindelige svarrække', () => {
  const [question, answer] = dialogue('Jeg cykler til Tved', 'Vil du have vejret med?')
  const history = [question!, { ...answer!, id: 'a1' }]
  const next = dialogue('Hvordan ser vejret ud på cykelturen?')
  expect(previousChoices([...history, ...next])?.id).toBe('a1')
  expect(previousChoices([...history, ...dialogue('Noget andet')])).toBeUndefined()
  expect(previousChoices([...history, next[0]!])).toBeUndefined()
  expect(previousChoices([...dialogue('Hjælp med kamera'), ...next])).toBeUndefined()
})

it('bruger samme vejrkladde fra begge cykelvalg og bevarer byvalg uden cykelkontekst', () => {
  const bikeChoices = followUps(dialogue('Jeg cykler til Tved', 'Vil du have vejret med?'), false)
  const light = bikeChoices[1]
  if (light?.kind !== 'draft') throw new Error('Mangler kladde til forlygten')
  expect(followUps(dialogue(light.text), false)).toEqual([
    { kind: 'panel', target: 'kamera', title: 'Vis med kamera' },
    { kind: 'draft', text: 'Hvordan ser vejret ud på cykelturen?', title: 'Se vejret' },
  ])
  expect(followUps(dialogue('Min lygte i skuret virker ikke'), false)[1]).toEqual({
    kind: 'panel', target: 'weather', title: 'Se vejret',
  })
})
