import { beforeEach, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { WorkPlan } from './WorkPlan'
import { Composer } from '../shell/Composer'
import { PermissionProvider } from '../../contexts/PermissionContext'
import { usePlanDraft } from '../../hooks/usePlanDraft'
import { planHistory, workPlans } from '../../lib/workPlan'
import type { ChatMessage } from '../../lib/apiTypes'
import type { ContentBlock } from '../../lib/sseProtocol'
import { messageToBlocks } from '../../lib/normalizeMessage'

const first = { id: 's1', content: 'Find kilden', status: 'in_progress' }
const next = { id: 's2', content: 'Læs filen', status: 'pending' }
const tool = (id: string, name: string, data: object, input = {}): ContentBlock =>
  ({ type: 'tool_use', id, name, input, status: 'done', result: JSON.stringify({ status: 'ok', ...data }) })
const list = tool('set', 'todo_set', { session_id: 'a', todos: [first, next] })
const reading = (text: string) => tool('read', 'read_file',
  { text, path: '/repo/src/main.ts', start_line: 41, end_line: 42 }, { path: 'src/main.ts', start_line: 41 })
const blocks = [list, tool('update', 'todo_update_status', { todo: { ...next, status: 'in_progress' } }),
  reading('linje A\nlinje B'), tool('done', 'todo_update_status', { todo: { ...next, status: 'completed' } })]
const message = (run: string, content = blocks): ChatMessage =>
  ({ id: 'message-' + run, role: 'assistant', run_id: run, created_at: '', content })
const send = vi.fn()
function Fixture({ sid = 'a', account = 'owner', items = [message('A')] }: {
  sid?: string; account?: string; items?: ChatMessage[]
}) {
  const draft = usePlanDraft(account, sid, 'project')
  return <PermissionProvider>
    <WorkPlan key={draft.key} source={{ session: sid, messages: items, draft }} expanded toggle={() => {}} />
    <Composer model="m" onSend={send} onStop={vi.fn()} streaming={false} sessionId={sid}
      getSessionId={async () => sid} showPermissions={false} planDraft={draft} />
  </PermissionProvider>
}
const button = (name: RegExp) => screen.getByRole('button', { name })
beforeEach(() => { localStorage.clear(); send.mockClear() })

it('keeps focus and the exact historical call through back, a new run, and a single explicit send', () => {
  const ui = render(<Fixture />)
  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Min kladde' } })
  expect(screen.getByText('1 af 2')).toBeVisible()
  fireEvent.click(button(/Læs filen/))
  fireEvent.click(button(/main.ts · L41/))
  ui.rerender(<Fixture items={[message('A'), message('B', [list, reading('ny A\nny B')])]} />)
  expect(screen.queryByText('ny B')).toBeNull()
  fireEvent.click(button(/42.*linje B/))
  fireEvent.click(button(/Føj linje 42/))
  expect(screen.getByRole('textbox')).toHaveValue('Min kladde')
  expect(send).not.toHaveBeenCalled()
  fireEvent.click(button(/Tilbage til trinnet/))
  expect(button(/main.ts · L41/)).toHaveFocus()
  fireEvent.keyDown(document.activeElement!, { key: 'Escape' })
  expect(button(/Læs filen/)).toHaveFocus()
  fireEvent.click(button(/^Send$/))
  expect(send).toHaveBeenCalledOnce()
  expect(send.mock.calls[0]?.[0]).toBe('Min kladde\n\nFilreference · /repo/src/main.ts:42 · tur A · kald read · besked message-A')
  expect(screen.queryByText(/main.ts:42/)).toBeNull()
})

it('does not move the reference to another user or session and supports removal', () => {
  const ui = render(<Fixture />)
  fireEvent.click(button(/Læs filen/))
  fireEvent.click(button(/main.ts · L41/))
  fireEvent.click(button(/Føj linje 41/))
  ui.rerender(<Fixture sid="b" items={[]} />)
  expect(screen.queryByText(/main.ts:41/)).toBeNull()
  ui.rerender(<Fixture account="member" items={[]} />)
  expect(screen.queryByText(/main.ts:41/)).toBeNull()
  ui.rerender(<Fixture />)
  fireEvent.click(button(/Fjern filreference/))
  expect(button(/^Send$/)).toBeDisabled()
})

it('retires a missing historical read instead of reopening the latest file', () => {
  const ui = render(<Fixture />)
  fireEvent.click(button(/Læs filen/))
  fireEvent.click(button(/main.ts · L41/))
  ui.rerender(<Fixture items={[message('A', blocks.slice(0, 2))]} />)
  expect(screen.getByRole('status')).toHaveTextContent('ikke længere tilgængeligt')
  expect(screen.queryByText('linje A')).toBeNull()
})

it('keeps side tasks, failed results and foreign sessions out and deduplicates replayed tool ids', () => {
  const history = planHistory([message('A'), message('B', [tool('xx', 'list_side_tasks', { todos: [first] })]),
    message('C', [tool('set', 'todo_set', { todos: [first], status: 'error' })])])
  const plans = workPlans('a', history, { id: 'A', blocks })
  expect(plans).toHaveLength(1)
  expect(plans[0]?.steps[0]?.status).toBe('pending')
  expect(plans[0]?.steps[1]?.calls).toHaveLength(1)
  expect(workPlans('b', planHistory([message('A', [list])]))).toEqual([])
})

it('reads actual paired tool_use and tool_result blocks and hides incomplete file lines', () => {
  const content = messageToBlocks({ content: '', content_json: [
    { type: 'tool_use', name: 'todo_list', id: 'list', input: {} },
    { type: 'tool_result', tool_use_id: 'list', content: JSON.stringify({ status: 'ok', todos: [first] }), status: 'done' },
  ] })
  const file = tool('r', 'read_file', { text: 'a\nb…', path: '/x', truncated: true }, { path: '/x' })
  const broken = tool('bad', 'read_file', { text: 'no', path: '/y' }, { path: '/x' })
  const plan = workPlans('a', planHistory([message('A', [...content, file, broken])]))[0]
  expect(plan?.steps[0]?.calls[0]?.file?.lines).toEqual(['a'])
  expect(plan?.steps[0]?.calls[1]?.file).toBeUndefined()
})

it('holder samme fil, linje og kald-id i to runder adskilt gennem valg, retur og kladde', () => {
  const read = (n: number) => ({ ...reading('første\nvalgt'), roundKey: 'A:round:' + n })
  const items = [message('A', [list, read(1), read(2)])]
  const ui = render(<Fixture items={items} />)
  fireEvent.click(button(/Find kilden/))
  expect(screen.getAllByRole('button', { name: /main.ts · L41/ })).toHaveLength(2)
  for (const n of [1, 2]) {
    const name = new RegExp('main.ts .*runde ' + n)
    fireEvent.click(button(name))
    fireEvent.click(button(/42.*valgt/))
    fireEvent.click(button(/Føj linje 42/))
    fireEvent.click(button(/Tilbage til trinnet/))
    expect(button(name)).toHaveFocus()
  }
  expect(screen.getAllByRole('button', { name: /Fjern filreference/ })).toHaveLength(2)
  fireEvent.click(button(/main.ts .*runde 2/))
  ui.rerender(<Fixture items={[message('A', [list, read(1)])]} />)
  expect(screen.getByText(/ikke længere tilgængeligt/)).toBeVisible()
  expect(send).not.toHaveBeenCalled()
})

it('bevarer aktive og gemte kald med samme id og deduplikerer replay af en runde', () => {
  const read = (n: number) => ({ ...reading('a\nb'), roundKey: 'A:round:' + n })
  const history = planHistory([message('A', [list, read(1)])])
  const plan = workPlans('a', history, { id:'A', blocks:[read(1), read(2)] })[0]
  expect(plan?.steps[0]?.calls.map(c => c.round)).toEqual(['A:round:1','A:round:2'])
})
