// Acceptkrav 05: «required fallback when unsupported client».
// En klient uden tillid til/kendskab til `registered_presentation` (gammel eller
// ikke-opt-in) skal stadig vise tekstsvaret, og maa ikke vise kortet.
import { expect, it } from 'vitest'
import { messageToBlocks } from './normalizeMessage'

it('gammel klient: tekstsvaret vises, ukendt kortblok droppes uden at tage teksten med', () => {
  const card = { type: 'registered_presentation', id: 'card-' + 'a'.repeat(32), name: 'list_side_tasks', label: 'Sideopgaver', result: 'Mine data' }
  const msg = { content: 'Du har 1 sideopgave: Min opgave', content_json: [card, { type: 'text', text: 'Du har 1 sideopgave: Min opgave' }] }
  const blocks = messageToBlocks(msg) as Array<{ type: string; text?: string; registeredPresentation?: boolean }>
  expect(blocks.some((b) => b.registeredPresentation)).toBe(false)
  expect(blocks.filter((b) => b.type === 'text').map((b) => b.text)).toEqual(['Du har 1 sideopgave: Min opgave'])
})
