import { describe, it, expect } from 'vitest'
import { render, fireEvent, waitFor } from '@testing-library/react'
import { FoldScenarie } from '../../test-support/FoldScenarie'
import type { ContentBlock } from '../../lib/sseProtocol'

/**
 * side-2974014f15 — code mode læste klientens VERBS-tabel i stedet for serverens
 * `working_step`. `wait_agents` står ikke i tabellen og gav «Bruger et værktøj…».
 * Vagten (`isMeaningfulStatus`) holder rå værktøjsnavne ude, som i chat mode.
 */

const koerende = (name: string): ContentBlock[] => [
  { type: 'tool_use', id: `${name}-1`, name, input: {}, status: 'running' },
]
const afsluttet = (name: string): ContentBlock[] => [
  { type: 'tool_use', id: `${name}-1`, name, input: {}, status: 'done' },
]
const linje = (c: HTMLElement) => c.querySelector('.rv-arbejdsfortaelling')?.textContent ?? null

describe('RaekkeTranskript — workingStep som levende kilde', () => {
  it('viser serverens working_step mens runden kører', async () => {
    const { container } = render(
      <FoldScenarie blocks={koerende('wait_agents')} streaming workingStep="Venter på agenter…" />)
    await waitFor(() => expect(linje(container)).toBe('Venter på agenter…'))
  })

  it('viser IKKE et råt værktøjsnavn — falder tilbage til describeTool', async () => {
    const { container } = render(
      <FoldScenarie blocks={koerende('wait_agents')} streaming workingStep="operator_bash" />)
    expect(linje(container)).not.toContain('operator_bash')
    await waitFor(() => expect(linje(container)).toBeTruthy())
  })

  it('workingStep=null falder tilbage uden at kaste', async () => {
    const { container } = render(
      <FoldScenarie blocks={koerende('wait_agents')} streaming workingStep={null} />)
    await waitFor(() => expect(linje(container)).toBeTruthy())
  })

  it('rundeetiketten vinder når runden er AFSLUTTET (ikke når den blot venter på syntese)', () => {
    // Kontrakten gælder den afsluttede runde: er turen slut, bærer linjen
    // resultatet i datid. Mens runden derimod afventer sin syntese, holder
    // beskrivelsen sig levende — se `RaekkeTranskript.rundeTrin.test.tsx` § 2.
    const { container } = render(
      <FoldScenarie blocks={afsluttet('wait_agents')} streaming={false} workingStep="Venter på agenter…"
        rundeEtiketter={{ 'wait_agents-1': 'Ventede på to agenter' }} />)
    // Uden streaming er turens fold lukket — åbn den, så runden rendres.
    const hoved = container.querySelector('.rv-tur')
    if (hoved?.getAttribute('aria-expanded') === 'false') fireEvent.click(hoved)
    expect(linje(container)).toBe('Ventede på to agenter')
  })
})
