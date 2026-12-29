import { fireEvent, render, renderHook, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { ChatMessage } from '../../lib/apiTypes'
import type { ContentBlock } from '../../lib/sseProtocol'
import { ArtifactNavigation } from '../../contexts/ArtifactNavigation'
import { useConversationEvidence, messageEvidence } from '../../hooks/useConversationEvidence'
import { usePlanDraft } from '../../hooks/usePlanDraft'
import { RecordedSources } from './RecordedSources'
import { EnvironmentSources } from './EnvironmentSources'
import { PanelProvider } from '../../contexts/PanelContext'
import { usePanel } from '../../hooks/usePanel'
import { InspectorPanel } from '../panel/InspectorPanel'
import { recordedExcerpt } from '../../lib/workPlan'

const base = 'https://api.example.org'
const tool = (id: string, name: string, input: object, result: object): ContentBlock => ({
  type: 'tool_use', id, name, input: { ...input }, status: 'done', result: JSON.stringify({ status: 'ok', ...result }),
})
const row = (run: string, content: ContentBlock[]): ChatMessage => ({
  role: 'assistant', id: 'm-' + run, run_id: run, created_at: '2026-12-27T18:00:00Z', content,
})
const sample = (run: string) => row(run, [
  tool('search', 'web_search', { query: run }, { url: 'https://docs.example.org/a', summary: run }),
  tool('test', 'bash', { command: 'pytest' }, { text: 'log-' + run, exit_code: 0 }),
  tool('edit', 'edit_file', { path: 'a.ts', old_text: 'før', new_text: 'efter-' + run },
    { path: '/repo/a.ts', replacements: 1, linjer_tilfoejet: 1, linjer_fjernet: 1 }),
  tool('read', 'read_file', { path: 'a.ts', start_line: 40 },
    { path: '/repo/a.ts', start_line: 40, end_line: 41, text: run + '\nvalgt' }),
])

it('resolves reused URLs and call IDs against the message that actually produced each link', () => {
  const { history } = messageEvidence([sample('old'), sample('new')], base)
  const open = vi.fn()
  const goToMessage = vi.fn()
  render(<ArtifactNavigation.Provider value={{ goToMessage, openOrigin: vi.fn(), openFile: vi.fn() }}>
    <EnvironmentSources sources={history.sources} open={open} />
  </ArtifactNavigation.Provider>)
  fireEvent.click(screen.getByText('docs.example.org · 2'))
  const buttons = screen.getAllByRole('button', { name: 'https://docs.example.org/a' })
  for (const [i, run] of ['old', 'new'].entries()) {
    fireEvent.click(buttons[i]!)
    const source = open.mock.lastCall![0]
    expect(source.run).toBe(run)
    expect(source.recordedTool.input.query).toBe(run)
    expect(source.recordedTool.result).toContain(run)
  }
  fireEvent.click(screen.getByRole('button', { name: /Gå til besked m-old/ }))
  expect(goToMessage).toHaveBeenCalledWith('m-old')
})

it('preserves the original log, diff and line reference when a later run reuses all IDs', () => {
  function Fixture({ rows }: { rows: ChatMessage[] }) {
    const draft = usePlanDraft('account', 'session', 'workspace')
    return <><RecordedSources records={messageEvidence(rows, base).records} draft={draft} />
      <output>{JSON.stringify(draft.items)}</output></>
  }
  const old = sample('old')
  const view = render(<Fixture rows={[old]} />)
  fireEvent.click(screen.getByText('Testlog · exit 0'))
  view.rerender(<Fixture rows={[old, sample('new')]} />)
  expect(screen.getByText('log-old')).toBeVisible()
  expect(screen.queryByText('log-new')).toBeNull()
  fireEvent.click(screen.getAllByText('Diff · a.ts')[1]!)
  expect(view.container.textContent).toContain('efter-old')
  expect(view.container.textContent).not.toContain('efter-new')
  fireEvent.click(screen.getAllByText('a.ts · L40–41')[1]!)
  fireEvent.click(screen.getByText('valgt'))
  fireEvent.click(screen.getByText('Føj linje 41 til kladden'))
  expect(JSON.parse(screen.getByRole('status').textContent!)).toEqual([
    { path: '/repo/a.ts', line: 41, run: 'old', message: 'm-old', call: 'read' },
  ])
})

it('only opens recorded attachments and inline code, excluding remote or unrelated files', () => {
  const file = (url: string): ContentBlock => ({ type: 'file', filename: 'rapport.pdf', url })
  const msg = row('a', [file('/files/rapport.pdf'), file('/files/rapport.pdf'), file('/account'),
    file('https://outside.example/files/private'), file('/files/../account'),
    { type: 'text', text: '```ts\n' + 'x\n'.repeat(16) + '```' }])
  const user = { ...row('b', [{ type: 'file', filename: 'input.md', attachment_id: 'attached' }]), role: 'user' as const }
  const { records } = messageEvidence([msg, user], base)
  expect(records).toHaveLength(3)
  const open = vi.fn()
  render(<RecordedSources records={records} open={open} />)
  for (const label of ['rapport.pdf', 'input.md', 'ts-kode']) {
    fireEvent.click(screen.getByText(label))
    fireEvent.click(screen.getByText(label === 'ts-kode' ? 'Vis kode' : 'Vis ' + label))
  }
  expect(open.mock.calls[0]![0].file.url).toBe('/files/rapport.pdf')
  expect(open.mock.calls[1]![0].file.attachment_id).toBe('attached')
  expect(open.mock.calls[2]![0].artifact.content).toBe('x\n'.repeat(16))
})

it('hides a saved copy during drain and clears all rows on a session mismatch', () => {
  const rows = [sample('old'), sample('live')]
  const stream = { status: 'done', blocks: [], activeRunId: 'live' }
  const { result, rerender } = renderHook(({ visible, enabled }) =>
    useConversationEvidence(rows, visible, base, enabled, stream, stream, false),
  { initialProps: { visible: rows.slice(0, 1), enabled: true } })
  expect(result.current.records.map(r => r.run)).toEqual(['old','old','old'])
  rerender({ visible: rows, enabled: true })
  expect(result.current.records).toHaveLength(6)
  rerender({ visible: rows, enabled: false })
  expect(result.current).toEqual({ sources: [], records: [], tools: [], agents: [] })
})

it('opens the saved line with its supplied revision and returns to the same button', () => {
  const git_sha = 'b'.repeat(40)
  const msg = row('old', [tool('read', 'read_file', { path: 'a.ts', start_line: 40 },
    { path: '/repo/a.ts', start_line: 40, end_line: 41, text: 'første\nsidste', git_sha })])
  const records = messageEvidence([msg], base).records
  function Fixture() {
    const panel = usePanel()
    const draft = usePlanDraft('account', 'session', 'workspace')
    return <>
      <RecordedSources records={records} draft={draft} />
      {panel.open && <InspectorPanel target={panel.target} page={panel.page} canGoBack={panel.canGoBack}
        onBack={panel.back} onClose={panel.close} onOpenTarget={panel.openTarget} />}
    </>
  }
  render(<PanelProvider defaultWidth={400}><Fixture /></PanelProvider>)
  fireEvent.click(screen.getByText('a.ts · L40–41'))
  fireEvent.click(screen.getByText('sidste'))
  const jump = screen.getByText('Vis gemt udsnit ved linje 41')
  fireEvent.click(jump)
  const panel = screen.getByRole('region', { name: 'Gemt filudsnit' })
  expect(panel).toHaveTextContent(git_sha)
  expect(panel).toHaveTextContent('Tur old · besked m-old · kald read')
  expect(panel.querySelector('[aria-current=true]')).toHaveFocus()
  expect(panel.querySelector('[aria-current=true]')).toHaveTextContent('41sidste')
  fireEvent.keyDown(document.activeElement!, { key: 'Escape' })
  expect(jump).toHaveFocus()
  expect(screen.queryByText('Git-revision ' + git_sha)).toBeNull()
})

it('does not infer a revision or open a mismatched line interval', () => {
  const read = sample('old').content[3]!
  if (read.type !== 'tool_use') throw Error('missing fixture')
  expect(recordedExcerpt(read)?.revision).toBeUndefined()
  expect(recordedExcerpt({ ...read, input: { path: 'a.ts', start_line: 42 } })).toBeUndefined()
  expect(recordedExcerpt({ ...read, input: { path: 'a.ts', end_line: 40 } })).toBeUndefined()
})

it('omits a partial line and refuses a shortened revision on a clipped historical read', () => {
  const read = tool('read', 'read_file', { path: 'a.ts', start_line: 40 }, {
    path: '/repo/a.ts', start_line: 40, end_line: 41, text: 'hele linjen\nafbr',
    git_sha: 'abc1234', truncated: true,
  })
  if (read.type !== 'tool_use') throw Error('missing fixture')
  expect(recordedExcerpt(read)).toEqual({
    path: '/repo/a.ts', first: 40, lines: ['hele linjen'], clipped: true,
  })
})

it('holder genbrugte kald adskilt ved opslag og ændret rækkefølge i én besked', () => {
  const part = (n: number) => sample(String(n)).content.map(b => b.type === 'tool_use'
    ? { ...b, roundKey: 'A:round:' + n } : b)
  const read = (ids: number[]) => messageEvidence([row('A', ids.flatMap(part))], base)
  const { records, history } = read([1, 2])
  expect(records).toHaveLength(6)
  expect(new Set(records.map(r => r.key))).toHaveLength(6)
  expect(history.sources.map(s => s.recordedTool?.input.query)).toEqual(['1', '2'])
  const ui = render(<RecordedSources records={records} />)
  fireEvent.click(screen.getByText(/Testlog .*runde 2/))
  ui.rerender(<RecordedSources records={read([2, 1]).records} />)
  expect(screen.getByText('log-2')).toBeVisible()
  expect(screen.queryByText('log-1')).toBeNull()
  fireEvent.click(screen.getByText(/a.ts · L40.*runde 1/))
  ui.rerender(<RecordedSources records={records} />)
  expect(screen.getByText('1 valgt')).toBeVisible()
  ui.rerender(<RecordedSources records={read([2]).records} />)
  expect(screen.getByText(/ikke længere tilgængelig/)).toBeVisible()
})

it('åbner webkilden med den valgte rundes resultat selv om svaret omtaler samme URL', () => {
  const calls = [1, 2].map(n => ({...sample(String(n)).content[0]!, roundKey: 'web:round:' + n}))
  const { history } = messageEvidence([row('web', [...calls, {type: 'text', text: 'https://docs.example.org/a'}])], base)
  const open = vi.fn()
  render(<EnvironmentSources sources={history.sources} open={open} />)
  fireEvent.click(screen.getByText('docs.example.org · 2'))
  fireEvent.click(screen.getByRole('button', {name: /docs.example.org.*runde 2/}))
  expect(open.mock.lastCall![0].recordedTool.input.query).toBe('2')
})
