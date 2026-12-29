import { foldToolResults } from '../../lib/foldToolResults'
import { fireEvent, render, waitFor } from '@testing-library/react'
import { expect, it } from 'vitest'
import { initialStreamState, streamReducer } from '../../lib/streamReducer'
import { MessageRow } from './MessageRow'

const key = 'run:round:1'

function checkCounts(button: Element, counts: string) {
  expect(button).not.toHaveTextContent(/underkald|fejlede|uden resultat|afbrudt|afvist/)
  const meta = button.parentElement!.querySelector('.rv-arbejdsdetaljer .rv-arbejdsmeta')
  expect(meta).toHaveTextContent(counts)
  expect(meta!.closest('.rv-arbejdsdetaljer')!.hasAttribute('hidden'))
    .toBe(button.getAttribute('aria-expanded') === 'false')
}
it.each(['chat', 'code'] as const)('%s keeps one round and shows only observed PTC children', async presentation => {
  let state = streamReducer({
    ...initialStreamState(), status: 'working', activeRunId: 'run', aktuelRunde: key,
    blocks: [{ type: 'text', text: 'Svar.', phase: 'final_answer', delivery: 'terminal', code_answer_protocol: 1 }],
  }, { type: 'content_block_start', index: 1, content_block: {
    type: 'tool_use', name: 'run_code', id: 'batch', round_key: key, input: { description: 'Samler data' },
  } })
  const view = () => <MessageRow
    presentation={presentation} role="assistant" density="compact" streaming status="working"
    finalAnswerStarted runId="run" turId="turn" blocks={state.blocks}
    workingStep="Kører code" workingStepRunde={key} />
  const {container, rerender} = render(view())
  const observe = (seq: number, status: string) => {
    state = streamReducer(state, { type: 'system_event', kind: 'ptc_subcall', payload: {
      run_id: 'run', round_key: key, tool_use_id: 'batch-' + seq, parent_tool_use_id: 'batch', seq,
      tool: seq === 1 ? 'read_file' : 'web_fetch', detail: seq === 1 ? 'Læser fil' : 'Henter webside',
      status, ...(status === 'running' ? {} : { duration_ms: 17 }),
    } })
    rerender(view())
  }
  await waitFor(() => expect(container.querySelector('.rv-arbejdsknap')).toHaveTextContent('Samler data'))
  const button = container.querySelector('.rv-arbejdsknap') as HTMLElement
  fireEvent.click(button)
  expect(button).not.toHaveTextContent('underkald')
  observe(1, 'running')
  checkCounts(button, '1 underkald')
  await waitFor(() => expect(button).toHaveTextContent('Læser fil'))
  observe(2, 'running')
  await waitFor(() => expect(button).toHaveTextContent('Henter webside'))
  expect(container.querySelectorAll('.rv-arbejdsdetaljer .rv-r[data-koerer]')).toHaveLength(3)
  observe(2, 'error')
  observe(2, 'running')
  await waitFor(() => expect(button).toHaveTextContent('Læser fil'))
  observe(1, 'done')
  await waitFor(() => expect(button).toHaveTextContent('Samler data'))
  const rows = container.querySelectorAll('.rv-arbejdsdetaljer .rv-r')
  expect(rows).toHaveLength(3)
  checkCounts(button, '2 underkald')
  expect(rows[1]).toHaveTextContent('Læser fil · trin 1')
  expect(rows[1]).toHaveTextContent('17 ms')
  expect(rows[2]).toHaveAttribute('data-fejl')
  expect(container.querySelectorAll('.rv-arbejdsrunde')).toHaveLength(1)
  expect(container.querySelector('.rv-arbejdsknap')).toBe(button)
  expect(button).toHaveAttribute('aria-expanded', 'true')
})

it.each(['chat', 'code'] as const)('%s resumes a still running sibling batch in the same round', async presentation => {
  let s: ReturnType<typeof initialStreamState> = { ...initialStreamState(), status: 'working', activeRunId: 'run', aktuelRunde: key }
  for (const [index, id] of ['first', 'second'].entries()) {
    s = streamReducer(s, { type: 'content_block_start', index, content_block: {
      type: 'tool_use', name: 'run_code', id, round_key: key,
      input: { description: index === 0 ? 'Samler data' : 'Anden batch' },
    } })
    s = streamReducer(s, { type: 'system_event', kind: 'ptc_subcall', payload: {
      run_id: 'run', round_key: key, tool_use_id: id + '-1', parent_tool_use_id: id, seq: 1,
      tool: index === 0 ? 'read_file' : 'search', detail: index === 0 ? 'Læser fil' : 'Søger i filer',
      status: 'running',
    } })
  }
  const view = () => <MessageRow presentation={presentation} role="assistant" density="compact"
    streaming status="working" runId="run" turId="turn" blocks={s.blocks}
    workingStep="Anden batch" workingStepRunde={key} />
  const {container, rerender} = render(view())
  const title = () => container.querySelector('.rv-arbejdsknap') as HTMLButtonElement
  await waitFor(() => expect(title()).toHaveTextContent('Søger i filer'))
  checkCounts(title(), '2 underkald')
  fireEvent.click(title())
  s = streamReducer(s, { type: 'system_event', kind: 'ptc_subcall', payload: {
    run_id: 'run', round_key: key, tool_use_id: 'second-1', parent_tool_use_id: 'second', seq: 1,
    tool: 'search', detail: 'Søger i filer', status: 'done', duration_ms: 37,
  } })
  s = streamReducer(s, { type: 'system_event', kind: 'tool_result', payload: {
    tool_use_id: 'second', status: 'ok', result: '{}',
  } })
  rerender(view())
  await waitFor(() => expect(title()).toHaveTextContent('Læser fil'))
  const details = container.querySelector('.rv-arbejdsdetaljer')!
  expect(details.querySelectorAll('.rv-r')).toHaveLength(4)
  expect(details.querySelectorAll('.rv-r')[0]).toHaveTextContent('Samler data')
  expect(details.querySelectorAll('.rv-r')[2]).toHaveTextContent('Anden batch')
})

it.each(['run_code', 'bash'])('keeps a single saved %s wrapper when flat progress repeats its result', async name => {
  const {container} = render(<MessageRow presentation="chat" role="assistant" density="compact"
    streaming={false} status="done" runId="run" blocks={[
      { type: 'tool_use', name, id: 'batch', roundKey: key, input: { description: 'Samler data' },
        result: '{}', status: 'done' },
      { type: 'progress', tool_use_id: 'batch', parent_tool_use_id: null, status: 'done', message: 'Samler data' },
      { type: 'progress', tool_use_id: 'other', parent_tool_use_id: null, status: 'done', message: 'Andet trin' },
      { type: 'text', text: 'Svar.', phase: 'final_answer', code_answer_protocol: 1, code_answer_start: true },
    ]} />)
  fireEvent.click(container.querySelector('.rv-tur')!)
  await waitFor(() => expect(container.querySelector('.rv-arbejdsknap')).not.toBeNull())
  fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
  fireEvent.click(container.querySelector('.rv-arbejdsdetaljer .rv-r:last-child')!)
  expect(container.querySelector('.rv-sporListe')).toHaveTextContent('Andet trin')
  expect(container.querySelector('.rv-sporListe')).not.toHaveTextContent('Samler data')
})

it.each(['chat', 'code'] as const)('%s keeps a live child ahead of a sibling script and stops at a new round', async presentation => {
  let s: ReturnType<typeof initialStreamState> = { ...initialStreamState(), status: 'working', activeRunId: 'run', aktuelRunde: key }
  const add = (index: number, name: string, id: string, description: string, round = key) => {
    s = streamReducer(s, { type: 'content_block_start', index, content_block: {
      type: 'tool_use', name, id, round_key: round, input: { description },
    } })
  }
  add(0, 'run_code', 'batch', 'Samler data')
  add(1, 'bash', 'script', 'Kontrollerer kode')
  const view = (round = key) => <MessageRow presentation={presentation} role="assistant" density="compact"
    streaming status="working" runId="run" turId="turn" blocks={s.blocks}
    workingStep={round === key ? 'Kontrollerer kode' : 'Næste runde'} workingStepRunde={round} />
  const {container, rerender} = render(view())
  const button = container.querySelector('.rv-arbejdsknap')!
  fireEvent.click(button)
  s = streamReducer(s, { type: 'system_event', kind: 'ptc_subcall', payload: {
    run_id: 'run', round_key: key, tool_use_id: 'child', parent_tool_use_id: 'batch', seq: 1,
    tool: 'read_file', detail: 'Læser fil', status: 'running',
  } })
  rerender(view())
  await waitFor(() => expect(button).toHaveTextContent('Læser fil'))
  s = streamReducer(s, { type: 'system_event', kind: 'tool_result', payload: {
    tool_use_id: 'script', status: 'error', result: 'afbrudt',
  } })
  rerender(view())
  await waitFor(() => expect(button).toHaveTextContent('Læser fil'))
  expect(button).toHaveAttribute('aria-expanded', 'true')
  expect(container.querySelectorAll('.rv-arbejdsknap')).toHaveLength(1)
  expect(container.querySelectorAll('.rv-arbejdsdetaljer .rv-r')).toHaveLength(3)
  expect(container.querySelectorAll('.rv-arbejdsdetaljer .rv-r[data-fejl]')).toHaveLength(1)
  const next = 'run:round:2'
  s = streamReducer(s, { type: 'system_event', kind: 'round_start', payload: {
    run_id: 'run', round_key: next, round_index: 2,
  } })
  add(2, 'bash', 'next', 'Næste runde', next)
  rerender(view(next))
  await waitFor(() => expect(container.querySelector('.rv-arbejdsknap[data-koerer]')).toHaveTextContent('Næste runde'))
})

it.each(['chat', 'code'] as const)('%s keeps parallel Bash reads distinct when they finish out of order', async presentation => {
  let state = streamReducer({
    ...initialStreamState(), status: 'working', activeRunId: 'run', aktuelRunde: key,
  }, { type: 'content_block_start', index: 0, content_block: {
    type: 'tool_use', name: 'run_code', id: 'batch', round_key: key, input: { description: 'Samler data' },
  } })
  function observe(seq: number, status: 'done' | 'running') {
    state = streamReducer(state, { type: 'system_event', kind: 'ptc_subcall', payload: {
      run_id: 'run', round_key: key, tool_use_id: 'batch-' + seq, parent_tool_use_id: 'batch', seq,
      tool: 'bash', detail: 'Kører kommando', status, ...(status === 'done' ? { duration_ms: 21 } : {}),
    } })
  }
  observe(1, 'running')
  observe(2, 'running')
  observe(2, 'done')
  observe(2, 'running')
  const {container} = render(<MessageRow presentation={presentation} role="assistant" density="compact"
    streaming status="working" runId="run" turId="turn" blocks={state.blocks}
    workingStep="Samler data" workingStepRunde={key} />)
  fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
  const rows = container.querySelectorAll('.rv-arbejdsdetaljer .rv-r')
  expect(rows).toHaveLength(3)
  const button = container.querySelector('.rv-arbejdsknap')!
  checkCounts(button, '2 underkald')
  await waitFor(() => expect(button).toHaveTextContent('Samler data'))
  expect(rows[1]).toHaveTextContent('Bash · trin 1')
  expect(rows[1]).toHaveAttribute('data-koerer')
  expect(rows[2]).toHaveTextContent('Bash · trin 2')
  expect(rows[2]).toHaveTextContent('Færdig · 21 ms')
  expect(rows[2]).not.toHaveAttribute('data-koerer')
})

it.each(['chat', 'code'] as const)('%s restores the parent and only observed Bash steps after reload', async presentation => {
  const first = { tool_use_id: 'c1', seq: 1, tool: 'bash', detail: 'Kører kommando', status: 'done', duration_ms: 10 }
  const last = { ...first, seq: 3, tool_use_id: 'c3', status: 'error', duration_ms: 23 }
  const blocks = foldToolResults([
    { type: 'tool_use', name: 'run_code', id: 'batch', round_key: key, input: { description: 'Samler data' } },
    { type: 'tool_result', tool_use_id: 'batch', round_key: key, status: 'done', ptc_children: [last, first, first] },
  ])
  const {container} = render(<MessageRow presentation={presentation} role="assistant" density="compact"
    streaming={false} status="done" runId="run" blocks={[
      ...blocks,
      { type: 'text', text: 'Svar.', phase: 'final_answer', code_answer_protocol: 1, code_answer_start: true },
    ]} />)
  fireEvent.click(container.querySelector('.rv-tur')!)
  const button = container.querySelector('.rv-arbejdsknap')!
  await waitFor(() => checkCounts(button, '2 underkald · 1 fejlede'))
  expect(button).toHaveTextContent('Samler data')
  expect(button.querySelector('.rv-turC')).not.toBeNull()
  expect(container.querySelectorAll('.rv-arbejdsrunde[data-fejl]')).toHaveLength(1)
  fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
  const rows = container.querySelectorAll('.rv-arbejdsdetaljer .rv-r')
  expect(rows).toHaveLength(3)
  expect(rows[0]).not.toHaveAttribute('data-fejl')
  expect(rows[1]).toHaveTextContent('Bash · trin 1')
  expect(rows[1]).toHaveTextContent('Færdig · 10 ms')
  expect(rows[2]).toHaveTextContent('Bash · trin 3')
  expect(rows[2]).toHaveTextContent('Fejl · 23 ms')
  expect(rows[2]).toHaveAttribute('data-fejl')
})

it.each(['chat', 'code'] as const)('%s keeps explicit Bash decisions through replay and history', async presentation => {
  const parent = { type: 'tool_use', name: 'run_code', id: 'batch', round_key: key, input: { description: 'Samler data' } } as const
  const children = ['denied', 'cancelled', undefined, 'proprietary'].map((reason, i) => ({
    tool_use_id: 'c' + i, seq: i + 1, tool: 'bash', detail: 'Bash', status: 'error', duration_ms: 10,
    ...(reason ? { failure_reason: reason } : {}),
  }))
  let s = streamReducer({
    ...initialStreamState(), status: 'working', activeRunId: 'run', aktuelRunde: key,
  }, { type: 'content_block_start', index: 0, content_block: parent })
  for (const child of [...children, ...children]) {
    s = streamReducer(s, { type: 'system_event', kind: 'ptc_subcall', payload: {
      run_id: 'run', round_key: key, parent_tool_use_id: 'batch', ...child,
    } })
  }
  const live = render(<MessageRow presentation={presentation} role="assistant" density="compact"
    streaming status="working" runId="run" turId="turn" blocks={s.blocks}
    workingStep="Samler data" workingStepRunde={key} />)
  const verify = (container: HTMLElement) => {
    fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
    const rows = container.querySelectorAll('.rv-arbejdsdetaljer .rv-r')
    expect(rows).toHaveLength(5)
    for (const [i, label] of ['Afvist', 'Afbrudt', 'Fejl', 'Fejl'].entries()) {
      expect(rows[i + 1]).toHaveTextContent('Bash · trin ' + (i + 1))
      expect(rows[i + 1]).toHaveTextContent(label + ' · 10 ms')
    }
    expect(container.querySelectorAll('.rv-arbejdsdetaljer .rv-r[data-fejl]')).toHaveLength(2)
    expect(container).not.toHaveTextContent('proprietary')
  }
  verify(live.container)
  live.unmount()
  const restored = foldToolResults([
    parent, { type: 'tool_result', tool_use_id: 'batch', round_key: key, status: 'done', ptc_children: children },
  ])
  const {container} = render(<MessageRow presentation={presentation} role="assistant" density="compact"
    streaming={false} status="done" runId="run" blocks={[
      ...restored, { type: 'text', text: 'Svar.', phase: 'final_answer', code_answer_protocol: 1, code_answer_start: true },
    ]} />)
  fireEvent.click(container.querySelector('.rv-tur')!)
  await waitFor(() => checkCounts(container.querySelector('.rv-arbejdsknap')!,
    '4 underkald · 1 afvist · 1 afbrudt · 2 fejlede'))
  verify(container)
})

it.each(['chat', 'code'] as const)('%s keeps bounded previews in their own rows live and after reload', async presentation => {
  const parent = { type: 'tool_use', name: 'run_code', id: 'batch', round_key: key, input: { description: 'Samler data' } } as const
  const children = ['git status', 'git log'].map((command_preview, index) => ({
    tool_use_id: 'p' + index, seq: index + 1, tool: 'bash', detail: 'Bash', status: index ? 'error' : 'done',
    duration_ms: 14, command_preview, exit_code: index, output_preview: index ? 'Fejltekst' : 'Rent\nTOKEN=PRIVATE',
    result: 'PRIVATE', args: 'PRIVATE',
  }))
  let s = streamReducer({
    ...initialStreamState(), status: 'working', activeRunId: 'run', aktuelRunde: key,
  }, { type: 'content_block_start', index: 0, content_block: parent })
  const push = (child: Record<string, unknown>) => {
    s = streamReducer(s, { type: 'system_event', kind: 'ptc_subcall', payload: {
      run_id: 'run', round_key: key, parent_tool_use_id: 'batch', ...child,
    } })
  }
  push({ ...children[0], status: 'running' })
  const view = () => <MessageRow presentation={presentation} role="assistant" density="compact"
    streaming status="working" runId="run" turId="turn" blocks={s.blocks}
    workingStep="Samler data" workingStepRunde={key} />
  const live = render(view())
  fireEvent.click(live.container.querySelector('.rv-arbejdsknap')!)
  const first = live.container.querySelector('[aria-label="Underkald"] button')!
  const program = live.container.querySelector('button.rv-program')!
  expect(first).toHaveAttribute('aria-expanded', 'false')
  expect(program).toHaveAttribute('aria-expanded', 'false')
  expect(live.container.querySelector('.rv-kommando')).toBeNull()
  fireEvent.click(first)
  expect(live.container).toHaveTextContent('git status')
  expect(live.container).not.toHaveTextContent('Rent')
  for (const c of [...children].reverse().concat(children)) push(c)
  live.rerender(view())
  const check = (container: HTMLElement) => {
    const rows = container.querySelectorAll('[aria-label="Underkald"] .rv-r')
    expect(rows).toHaveLength(2)
    const one = rows[0]!.querySelector('button')!
    const two = rows[1]!.querySelector('button')!
    expect(two).toHaveAttribute('aria-expanded', 'false')
    expect(container.querySelector('button.rv-program')).toHaveAttribute('aria-expanded', 'false')
    if (container === live.container) expect(one).toHaveAttribute('aria-expanded', 'true')
    else {
      expect(one).toHaveAttribute('aria-expanded', 'false')
      fireEvent.click(one)
    }
    expect(rows[1]!.querySelector('.rv-kommando')).toBeNull()
    fireEvent.click(two)
    expect(rows[0]).toHaveTextContent(/git status.*Rent.*exit code 0/)
    expect(rows[1]).toHaveTextContent(/git log.*Fejltekst.*exit code 1/)
    expect(container).not.toHaveTextContent('PRIVATE')
    expect(container.querySelector('.rv-arbejdsknap')).not.toHaveTextContent(/git status|git log|Rent|Fejltekst/)
  }
  check(live.container)
  live.unmount()
  const restored = foldToolResults([
    parent, { type: 'tool_result', tool_use_id: 'batch', round_key: key, status: 'done', ptc_children: children },
  ])
  const {container} = render(<MessageRow presentation={presentation} role="assistant" density="compact"
    streaming={false} status="done" runId="run" blocks={[
      ...restored, { type: 'text', text: 'Svar.', phase: 'final_answer', code_answer_protocol: 1, code_answer_start: true },
    ]} />)
  fireEvent.click(container.querySelector('.rv-tur')!)
  await waitFor(() => expect(container.querySelector('.rv-arbejdsknap')).toBeTruthy())
  fireEvent.click(container.querySelector('.rv-arbejdsknap')!)
  check(container)
})
