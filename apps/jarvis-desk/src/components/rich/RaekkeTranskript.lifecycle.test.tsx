import { render, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { RaekkeTranskript } from './RaekkeTranskript'
import type { ContentBlock } from '../../lib/sseProtocol'

const tool = (id: string, complete = false): ContentBlock => ({
  type: 'tool_use', id, name: 'bash', input: { command: id }, status: 'done',
  ...({ roundComplete: complete }),
})

/** Et kald der bærer den `roundId` runtime giver runden — det er den identitet
 *  `starterNyRunde` måler på. */
const toolR = (id: string, roundId: string, complete = false): ContentBlock => ({
  ...tool(id, complete), ...({ roundId }),
})

describe('round lifecycle before paced synthesis', () => {
  it('holder linjen aktiv efter mekanisk afslutning og overdrager først når syntesen skriver', async () => {
    const { container, rerender } = render(<RaekkeTranskript blocks={[tool('a')]} streaming />)
    const first = container.querySelector('.rv-arbejdsrunde')!
    expect(first).toHaveAttribute('data-aktiv-runde')

    // `round_complete` = mekanisk afslutning. Linjen bliver STÅENDE aktiv mens
    // syntesen afventes — det er hele rettelsen. Målt 30/11-2026 forsvandt den
    // 57 ms efter grænsen, 2,3 s før syntesen begyndte at skrive.
    rerender(<RaekkeTranskript blocks={[tool('a', true)]} streaming />)
    expect(first).toHaveAttribute('data-mechanical-complete', 'true')
    expect(first).toHaveAttribute('data-round-state', 'active')
    expect(first).toHaveAttribute('data-aktiv-runde')

    // Syntesen begynder at skrive → overdragelsen starter, og linjen er ikke
    // længere aktiv mens den afvikler.
    const medSyntese: ContentBlock[] = [tool('a', true), { type: 'text', text: 'Synthesis', phase: 'commentary' }]
    rerender(<RaekkeTranskript blocks={medSyntese} streaming skjulAktivRunde />)
    expect(first).not.toHaveAttribute('data-aktiv-runde')
    await waitFor(() => expect(first).toHaveAttribute('data-round-state', 'settled'))

    // Monoton: et skift i pacerens tilstand må ikke kalde linjen tilbage.
    rerender(<RaekkeTranskript blocks={medSyntese} streaming skjulAktivRunde={false} />)
    expect(first).toHaveAttribute('data-round-state', 'settled')
    expect(first).not.toHaveAttribute('data-aktiv-runde')

    // En ny runde må ikke genoplive den efterladte linje.
    rerender(<RaekkeTranskript blocks={[...medSyntese, toolR('b', 'r2')]} streaming />)
    expect(container.querySelector('.rv-arbejdsrunde')).toBe(first)
    expect(first).toHaveAttribute('data-round-state', 'settled')
  })

  it('overdrager en tur uden syntese, så linjen ikke bliver hængende', async () => {
    // Agentic-vejen kan mangle `round_complete`; så er det turens slutning der
    // bærer overdragelsen — ikke et ur. Kravet er at INTET står tilbage som
    // aktivt: den terminale visning må ikke efterlade en linje der «kører».
    const { container, rerender } = render(<RaekkeTranskript blocks={[tool('a')]} streaming />)
    expect(container.querySelector('[data-aktiv-runde]')).not.toBeNull()
    rerender(<RaekkeTranskript blocks={[tool('a')]} streaming={false} />)
    expect(container.querySelector('[data-aktiv-runde]')).toBeNull()
    // Afviklingen er fadets afslutning, ikke et ur — så den lander en frame
    // senere. Kravet er at INTET står tilbage som aktivt eller afviklende.
    await waitFor(() => {
      for (const r of Array.from(container.querySelectorAll('.rv-arbejdsrunde'))) {
        expect(r.getAttribute('data-round-state')).toBe('settled')
      }
    })
  })

  it('keeps an explicit partial answer visible when a later tool arrives', () => {
    const blocks: ContentBlock[] = [tool('a'), { type: 'text', text: 'Answer A', phase: 'final_answer' }, tool('b')]
    const { container } = render(<RaekkeTranskript blocks={blocks} streaming />)
    expect(container.querySelector('.rv-svar')).toHaveTextContent('Answer A')
  })

  // Codex' tidslinje gjorde den sene runde til et `rv-historisk-runde`-element
  // inde i besvarelsen. Main's model ejer den som `rv-sen-runde` paa sin EGEN
  // plads i svar-lanen — samme adfaerd, den model der faktisk renderer.
  it('beholder den sene runde paa sin plads naar hovedet foldes ud', () => {
    const blocks: ContentBlock[] = [tool('a', true), { type: 'text', text: 'Answer A', phase: 'final_answer' },
      tool('b'), { type: 'text', text: 'Answer B', phase: 'final_answer' }]
    const { container, rerender } = render(<RaekkeTranskript blocks={blocks} streaming />)
    const sen = container.querySelector('.rv-sen-runde')
    expect(sen).not.toBeNull()
    // Runden staar MELLEM de to synteser — dens oprindelige plads.
    expect(sen!.previousElementSibling).toHaveTextContent('Answer A')
    expect(sen!.nextElementSibling).toHaveTextContent('Answer B')

    rerender(<RaekkeTranskript blocks={blocks} streaming={false} finalAnswerStarted />)
    // Samme node efter turen er slut — pladsen og identiteten er bevaret.
    expect(container.querySelector('.rv-sen-runde')).toBe(sen)
  })
})

it('lader ikke en tænkeblok alene åbne en ny arbejdsrunde', () => {
  const thought = (id: string): ContentBlock => ({ type: 'thinking', blokId: id, thinking: id, seconds: 2 })
  const blocks: ContentBlock[] = [thought('thought-one'), toolR('one', 'r1', true), thought('thought-two')]
  const { container, rerender } = render(<RaekkeTranskript blocks={blocks} streaming />)
  // Tanken efter `round_complete` er forberedelse til syntesen eller det næste
  // arbejde — ikke en ny rundes visuelle identitet. Målt 30/11-2026 gav den sin
  // egen sektion med `overdraget = false`, altså en ny AKTIV rundelinje.
  expect(container.querySelectorAll('[data-code-round]')).toHaveLength(1)
  // Først når et kald med en ANDEN roundId ankommer, åbner runden — og tanken
  // følger med over som dens indledning, så indhold og ejerskab bevares.
  rerender(<RaekkeTranskript blocks={[...blocks, toolR('two', 'r2')]} streaming />)
  const rounds = Array.from(container.querySelectorAll('[data-code-round]'))
  expect(rounds).toHaveLength(2)
  expect(rounds[1]).toHaveTextContent('thought-two')
})

it('does not split parallel completed calls into separate rounds', () => {
  const { container } = render(<RaekkeTranskript blocks={[tool('one', true), tool('two', true)]} streaming />)
  expect(container.querySelectorAll('[data-code-round]')).toHaveLength(1)
})
