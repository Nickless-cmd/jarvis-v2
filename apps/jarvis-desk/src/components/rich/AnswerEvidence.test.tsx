import { fireEvent, render, screen, within } from '@testing-library/react'
import { expect, it, onTestFinished, vi } from 'vitest'
import type { ContentBlock } from '../../lib/sseProtocol'
import { MessageRow } from './MessageRow'

function evidence(id: string): ContentBlock[] {
  return [
    { type: 'tool_use', name: 'bash', id: 'test-' + id, input: { command: 'python -m pytest -q' }, status: 'done',
      result: JSON.stringify({ status: 'ok', exit_code: 1, text: 'FEJL-' + id }) },
    { type: 'tool_use', name: 'edit_file', id: 'edit-' + id, status: 'done',
      input: { path: 'src/ui.ts', old_text: 'før', new_text: 'efter-' + id },
      result: JSON.stringify({ status: 'ok', path: '/repo/src/ui.ts', replacements: 1, linjer_tilfoejet: 1, linjer_fjernet: 1 }) },
    { type: 'text', text: 'Svar' },
  ]
}
function row(id: string, presentation: 'code' | 'chat', pacing = false, blocks = evidence(id)) {
  return <MessageRow sessionId="session" runId={id} beskedId={'answer-' + id} presentation={presentation}
    role="assistant" status="done" density="compact" streaming={false} blocks={blocks} paceFinalAnswer={pacing} />
}

it.each(['chat','code'] as const)('shows exact historical evidence after the last visible text in %s', mode => {
  const view = render(row('old', mode, true))
  expect(screen.queryByText('Se tests')).toBeNull()
  expect(screen.queryByText('Gennemgå diff')).toBeNull()
  view.rerender(row('old', mode))
  const old = screen.getByRole('region', { name: 'Dokumentation for dette svar' })
  expect(old).toHaveClass('flade-ankomst')
  fireEvent.click(within(old).getByText('Se tests'))
  expect(within(old).getByText('FEJL-old')).toBeInTheDocument()
  fireEvent.click(within(old).getByText('Gennemgå diff'))
  expect(old.textContent).toContain('efter-old')
  expect(within(old).queryByText('FEJL-old')).toBeNull()
  view.rerender(row('later', mode))
  const later = screen.getByRole('region', { name: 'Dokumentation for dette svar' })
  expect(later).not.toHaveClass('flade-ankomst')
  expect(later.textContent).not.toContain('efter-old')
  fireEvent.click(within(later).getByText('Se tests'))
  expect(within(later).getByText('FEJL-later')).toBeInTheDocument()
  fireEvent.click(within(later).getByText('Gennemgå diff'))
  expect(later.textContent).toContain('efter-later')
  expect(within(later).queryByText('Nulstil')).toBeNull()
})

it('rejects prose, incomplete calls, malformed output, mixed commands and a mismatched write', () => {
  const blocks: ContentBlock[] = [
    { type: 'text', text: 'pytest passed, nulstil repo' },
    { type: 'tool_use', name: 'bash', id: '1', status: 'running', input: { command: 'pytest' } },
    { type: 'tool_use', name: 'bash', id: '2', status: 'done', input: { command: 'pytest' }, result: 'ok' },
    { type: 'tool_use', name: 'bash', id: '3', status: 'done', input: { command: 'pytest && echo something' },
      result: JSON.stringify({ status: 'ok', exit_code: 0, text: 'ok' }) },
    { type: 'tool_use', name: 'edit_file', id: '4', status: 'done', input: { path: 'a', old_text: 'x', new_text: 'y' },
      result: JSON.stringify({ status: 'ok', path: 'b', replacements: 1, linjer_tilfoejet: 1, linjer_fjernet: 1 }) },
  ]
  render(row('no-proof', 'chat', false, blocks))
  expect(screen.queryByLabelText('Dokumentation for dette svar')).toBeNull()
})

it.each(['chat','code'] as const)('bevarer begge runders testlog og diff uden at gentage replay i %s', mode => {
  const errors = vi.spyOn(console, 'error')
  onTestFinished(() => { errors.mockRestore() })
  const part = (n: number) => evidence(String(n)).map(b => b.type === 'tool_use'
    ? { ...b, id: b.name, roundKey: 'same:round:' + n } : b)
  const view = render(row('same', mode, false, [...part(1), ...part(2), ...part(2)]))
  const region = screen.getByRole('region', { name: 'Dokumentation for dette svar' })
  fireEvent.click(within(region).getByText('Se tests'))
  expect(within(region).getByText('FEJL-1')).toBeVisible()
  expect(within(region).getByText('FEJL-2')).toBeVisible()
  expect(region).toHaveTextContent('runde 2')
  fireEvent.click(within(region).getByText('Gennemgå diff'))
  expect(region).toHaveTextContent('efter-1')
  expect(region).toHaveTextContent('efter-2')
  expect(region.querySelectorAll('.diffview')).toHaveLength(2)
  view.rerender(row('same', mode, false, part(2)))
  expect(region).not.toHaveTextContent('efter-1')
  expect(region).toHaveTextContent('efter-2')
  expect(errors.mock.calls.filter(([msg]) => String(msg).includes('same key'))).toEqual([])
})
