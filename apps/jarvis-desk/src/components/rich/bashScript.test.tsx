import { act, fireEvent, render, renderHook } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { ContentBlock, PtcChild } from '../../lib/sseProtocol'
import { useBashTitel } from './useBashTitel'
import { TerminalKald } from './KaldFold'
import { samletTitel } from './samletTitel'
import { scriptStart } from './bashScript'

type Kald = Extract<ContentBlock, {type: 'tool_use'}>
const command = "python3 - <<'PY'\nprint('INDE I SCRIPT')\nTOKEN=HEMMELIG\nPY"
const direct: Kald = {type:'tool_use', id:'d', name:'operator_bash', roundKey:'r',
  input:{command}, status:'running', liveOutputSeq:1}
const child: PtcChild = {id:'c',seq:1,tool:'bash',detail:'Bash',status:'running',commandPreview:command}
const program: Kald = {...direct,id:'p',name:'run_code',input:{},ptcChildren:[child]}

it.each([direct,program])('keeps script source inside a single fold for $name', b => {
  const {container} = render(<TerminalKald b={b} streaming />)
  const button = container.querySelector('.rv-kald-trin')!
  expect(button).toHaveTextContent('Kør script')
  expect(container).not.toHaveTextContent(/INDE I SCRIPT|HEMMELIG/)
  expect(container.querySelectorAll('.rv-kald-trin')).toHaveLength(1)
  fireEvent.click(button)
  expect(container).toHaveTextContent('INDE I SCRIPT')
  expect(container).not.toHaveTextContent('HEMMELIG')
  expect(container).toHaveTextContent('[skjult]')
})

it.each([direct,program])('paces the interpreter without copying the script body for $name', b => {
  const {result} = renderHook(() => useBashTitel([b], true, 44, ''))
  expect(result.current?.tekst).toBe('Kør script')
  act(() => result.current?.videre?.())
  expect(result.current?.tekst).toBe('python3 - <<…')
})

it.each([['python3 -c','python3 -c …'],['node -e','node -e …'],['bash -c','bash -c …']])(
  'uses one script label for %s in live and completed rounds', (prefix, preview) => {
    const cmd = prefix + " 'echo PRIVATE; git status'"
    const b = {...direct, input:{command:cmd,description:'Kontrollér projektet'}}
    const {result} = renderHook(() => useBashTitel([b],true,44,''))
    expect(result.current?.tekst).toBe('Kontrollér projektet')
    act(() => result.current?.videre?.())
    expect(result.current?.tekst).toBe(preview)
    const done = {...program,status:'done' as const,result:'ok',
      ptcChildren:[{...child,status:'done' as const,commandPreview:cmd}]}
    expect(samletTitel([done],{})).toBe('Kørte et script')
  })

it.each([
  ["/opt/conda/envs/ai/bin/python -B - <<'PY'", 'python -B - <<…'],
  ["cd src && python3.11 -u - <<'PY'", 'python3.11 -u - <<…'],
  ['bash -lc', 'bash -lc …'],
  ['sh -eu -c', 'sh -eu -c …'],
  ['node --input-type=module --eval', 'node --input-type=module --eval …'],
])('keeps script flags but omits code in direct and PTC titles for %s', (prefix, preview) => {
  const cmd = prefix + (prefix.includes('<<') ? '\nPRIVATE\nPY' : " 'echo PRIVATE'")
  const done = {...program,status:'done' as const,result:'ok',
    ptcChildren:[{...child,status:'done' as const,commandPreview:cmd}]}
  expect(samletTitel([done],{})).toBe('Kørte et script')
  const native = {...direct, input:{command:cmd}}
  const ptc = {...program, ptcChildren:[{...child,commandPreview:cmd}]}
  for (const b of [native, ptc]) {
    const {result} = renderHook(() => useBashTitel([b], true, 44, ''))
    expect(result.current?.tekst).toBe('Kør script')
    act(() => result.current?.videre?.())
    expect(result.current?.tekst).toBe(preview)
    const {container} = render(<TerminalKald b={b} streaming />)
    expect(container).not.toHaveTextContent('PRIVATE')
    expect(container.querySelectorAll('.rv-kald-trin')).toHaveLength(1)
  }
})

it.each(['python3 -m pytest -c local.ini', 'curl -u user:PRIVATE', 'bash <<< PRIVATE',
  'node --require preload.js -e PRIVATE', 'python3 script.py -c PRIVATE', 'git status && ls'])(
  'does not treat %s as an inline script', cmd => {
    expect(scriptStart(cmd)).toBeUndefined()
  })

it('keeps credentials masked in ordinary commands', () => {
  const b = {...direct, input:{command:'curl -u user:PRIVATE https://example.invalid'}}
  const {result} = renderHook(() => useBashTitel([b], true, 44, ''))
  act(() => result.current?.videre?.())
  expect(result.current?.tekst).toBe('curl [skjult]')
})
