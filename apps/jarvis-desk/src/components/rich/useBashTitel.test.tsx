import { act, renderHook, render, waitFor } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { ContentBlock, PtcChild } from '../../lib/sseProtocol'
import { MessageRow } from './MessageRow'
import { kortKommando, useBashTitel } from './useBashTitel'
import { titelTegn } from './titelTegn'

function child(seq: number, status: PtcChild['status'] = 'running', commandPreview = 'git status'): PtcChild {
  return { seq, id: 'step-' + seq, detail: 'Bash', tool: 'bash', commandPreview, status }
}

function program(ptcChildren: PtcChild[], roundKey = 'run:round:1'): Extract<ContentBlock, {type: 'tool_use'}> {
  return { type: 'tool_use', status: 'running', id: 'program', name: 'run_code', roundKey,
    input: { description: 'Undersøger projektet', code: 'PRIVATE_WRAPPER' }, ptcChildren }
}

it('masks before shortening, keeps graphemes and never splits a command into invented calls', () => {
  expect(titelTegn('🇩🇰👨‍💻a\u030a')).toHaveLength(3)
  expect(kortKommando('git status && ls\npwd', 60)).toBe('git status && ls ↵ pwd')
  expect(kortKommando('git log ' + 'x'.repeat(90) + ' TOKEN=PRIVATE', 26)).toMatch(/^git log .*….*\[skjult\]$/)
})

it('only paints new calls, including two fast identical observations once each', () => {
  const old = child(1, 'done', 'ls old')
  const {result, rerender} = renderHook((children: PtcChild[]) => useBashTitel([program(children)], true, 36, ''), {initialProps:[old]})
  expect(result.current).toBeUndefined()
  const all = [old, child(2, 'done'), child(3, 'done')]
  rerender(all)
  for (let i = 0; i < 2; i++) {
    expect(result.current?.tekst).toBe('Tjek ændringer i Git')
    act(() => result.current?.videre?.())
    expect(result.current?.tekst).toBe('git status')
    act(() => result.current?.videre?.())
  }
  rerender([...all])
  expect(result.current).toBeUndefined()
})

it('preempts old steps, ignores a stale advance and drops the queue on round change, error and handoff', () => {
  const {result, rerender} = renderHook(({b, active}) => useBashTitel([b], active, 36, ''),
    {initialProps: { b: program([child(1)]), active: true }})
  const stale = result.current?.videre
  rerender({b: program([child(1, 'done'), child(2, 'running', 'ls src')]), active: true})
  act(() => stale?.())
  expect(result.current?.tekst).toBe('Undersøg mappen')
  act(() => result.current?.videre?.())
  expect(result.current?.tekst).toBe('ls src')
  rerender({b: program([child(1)], 'next'), active: true})
  expect(result.current?.tekst).toBe('Tjek ændringer i Git')
  for (const b of [program([child(1, 'error')]), program([child(1)], 'next'), {...program([child(1)]), roundComplete: true}]) {
    rerender({b, active: b.roundKey !== 'next'})
    expect(result.current).toBeUndefined()
  }
})

it.each(['chat', 'code'] as const)('uses the same line in %s, commands only in Code', async presentation => {
  const b = program([child(1, 'running', 'git status TOKEN=PRIVATE')])
  const view = (blocks: ContentBlock[]) => <MessageRow presentation={presentation} role="assistant"
    density="compact" streaming status="working" runId="run" turId="turn" blocks={blocks} />
  const {container, rerender} = render(view([b]))
  const line = container.querySelector('.rv-arbejdsknap')!
  if (presentation === 'code') {
    await waitFor(() => expect(line).toHaveTextContent('Tjek ændringer i Git'))
    await waitFor(() => expect(line).toHaveTextContent('git status TOKEN=[skjult]'), {timeout: 2200})
    expect(line.outerHTML).not.toContain('PRIVATE')
    rerender(view([b, {type:'approval', approval_id:'1', tool:'bash', action:'read', status:'pending'}]))
    expect(line.querySelector('.rv-live-kommando')).toBeNull()
  } else {
    await waitFor(() => expect(line).toHaveTextContent('Undersøger projektet'))
    expect(line).not.toHaveTextContent('git status')
  }
  expect(container.querySelector('.rv-arbejdsknap')).toBe(line)
})
