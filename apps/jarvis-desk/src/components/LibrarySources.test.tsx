import { useState } from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { SessionSearch } from './SessionSearch'
import { RecordedSources } from './code/RecordedSources'
import { EnvironmentSources } from './code/EnvironmentSources'
import { SourceLibraryProvider, useSourceDestination } from '../contexts/SourceLibrary'
import { ArtifactNavigation } from '../contexts/ArtifactNavigation'
import { messageEvidence } from '../hooks/useConversationEvidence'
import type { ChatMessage } from '../lib/apiTypes'
import type { ContentBlock } from '../lib/sseProtocol'
import { recordedSources } from '../lib/recordedSources'

vi.mock('../lib/artefakter', () => ({
  hentArtefakter: async () => ({ ok: true, artifacts: [] }), laesKodeMappe: () => ({ root: 'repo' }),
}))
const config = { apiBaseUrl: 'https://example.test', authToken: null }
const noop = () => {}
const jump = vi.fn()
const web = vi.fn()
const tool = (id: string, name: string, input: object, result: object): ContentBlock => ({
  type: 'tool_use', id, name, input: { ...input }, status: 'done',
  result: JSON.stringify({ status: 'ok', ...result }),
})
function message(run: string, content: ContentBlock[]): ChatMessage {
  return { role: 'assistant', id: 'm-' + run, run_id: run, created_at: '2026-12-27T18:00:00Z', content }
}
const data = messageEvidence(['old', 'two', 'three', 'new'].map(run => message(run, [
  tool('log', 'tail_log', { service: 'jarvis' }, { service: 'jarvis', log: 'service-' + run }),
  tool('check', 'bash', { command: 'pytest -q' }, { exit_code: 1, text: 'summary\nFAILED tests/' + run + '.py::test_result' }),
  tool('url', 'web_search', { query: run }, { url: 'https://docs.example.org/a', summary: run }),
])), config.apiBaseUrl)
const visible = { records: data.records, sources: data.history.sources }

function Host({ session = 'one' }: { session?: string }) {
  const [dialog, show] = useState(true)
  const [panel, open] = useState(false)
  const request = useSourceDestination(session, session === 'one' ? visible : { records: [], sources: [] }, () => open(true))
  return <>
    <button onClick={() => show(true)}>Bibliotek igen</button>
    <SessionSearch open={dialog} initial="library" config={config} onSelect={noop} onClose={() => show(false)}
      indexes={{ sessionIds: new Set(), artifact: noop, gallery: noop, session: noop }} />
    {panel && session === 'one' && <ArtifactNavigation.Provider value={{goToMessage:jump,openFile:noop,openOrigin:()=>false}}>
      <RecordedSources records={visible.records} request={request?.kind === 'record' ? request : undefined} />
      <EnvironmentSources sources={visible.sources} open={web} request={request?.kind === 'web' ? request : undefined} />
    </ArtifactNavigation.Provider>}
  </>
}

it('opens an old journal beyond the first six records and returns to its own message', async () => {
  render(<SourceLibraryProvider><Host /></SourceLibraryProvider>)
  const input = screen.getByRole('textbox', { name: 'Bibliotek' })
  fireEvent.change(input, { target: { value: 'service-old' } })
  expect(screen.getByText('Journal · jarvis')).toBeVisible()
  fireEvent.keyDown(input, { key: 'Enter' })
  const log = await screen.findByText('service-old')
  const row = log.closest<HTMLElement>('.source-record')!
  await waitFor(() => expect(row.querySelector('[aria-expanded=true]')).toHaveFocus())
  expect(screen.queryByText('service-new')).toBeNull()
  fireEvent.click(within(row).getByRole('button', { name: 'Gå til besked m-old · tur old' }))
  expect(jump).toHaveBeenCalledWith('m-old')
})

it('waits for the extra rows to mount even if the next frame arrives before selection commits', async () => {
  const frame = vi.spyOn(window, 'requestAnimationFrame').mockImplementation(fn => {
    fn(0)
    return 1
  })
  try {
    render(<SourceLibraryProvider><Host /></SourceLibraryProvider>)
    const input = screen.getByRole('textbox', { name: 'Bibliotek' })
    fireEvent.change(input, { target: { value: 'service-old' } })
    fireEvent.keyDown(input, { key: 'Enter' })
    const row = (await screen.findByText('service-old')).closest<HTMLElement>('.source-record')!
    expect(row.querySelector('[aria-expanded=true]')).toHaveFocus()
  } finally { frame.mockRestore() }
})

it('jumps to the failing line of the correct run and selects a reused web address inside its domain', async () => {
  render(<SourceLibraryProvider><Host /></SourceLibraryProvider>)
  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'tests/old.py' } })
  fireEvent.click(screen.getByText('Testlog · exit 1'))
  fireEvent.click(await screen.findByRole('button', { name: /L2 FAILED tests\/old/ }))
  await waitFor(() => expect(document.querySelector('mark')).toHaveFocus())
  expect(document.querySelector('mark')).toHaveTextContent('FAILED tests/old.py::test_result')
  fireEvent.click(screen.getByText('Bibliotek igen'))
  const dialog = within(screen.getByRole('dialog'))
  fireEvent.change(dialog.getByRole('textbox'), { target: { value: 'docs.example.org' } })
  fireEvent.click(dialog.getByText(/Tur old/))
  await waitFor(() => expect(document.querySelector('details')).toHaveAttribute('open'))
  fireEvent.click(document.activeElement!)
  expect(web.mock.calls.at(-1)?.[0].message).toBe('m-old')
})

it('removes library hits on session change', () => {
  const view = render(<SourceLibraryProvider><Host /></SourceLibraryProvider>)
  expect(screen.getAllByText('Journal · jarvis')).toHaveLength(4)
  view.rerender(<SourceLibraryProvider><Host session="other" /></SourceLibraryProvider>)
  expect(screen.queryByText('Journal · jarvis')).toBeNull()
})

it('accepts only bound journal excerpts and direct commands, never assistant prose or failed calls', () => {
  const result = { exit_code: 0, text: 'journal entry' }
  const input = { command: 'journalctl -u jarvis' }
  const rows = recordedSources(message('one', [
    { type: 'text', text: 'journalctl -u jarvis' },
    tool('direct','operator_bash',input,result),
    tool('compound','bash',{command: 'journalctl | cat'},result),
    tool('failed','bash',input,{...result,exit_code:1}),
    tool('empty','bash',input,{...result,text:'-- No entries --'}),
    tool('mismatch','tail_log',{service:'a'},{service:'b',log:'unknown'}),
    tool('error','tail_log',{service:'a'},{service:'a',stderr:'error',log:'partial'}),
  ]), config.apiBaseUrl)
  expect(rows.map(r => r.item)).toEqual([{kind:'journal',service:'journalctl',text:result.text,call:'direct'}])
})
