import { fireEvent, render } from '@testing-library/react'
import { it, expect } from 'vitest'
import { KommandoDetalje, UnderkaldDetalje } from './KommandoDetalje'
import { TerminalKald } from './KaldFold'

const base = { type: 'tool_use' as const, id: 'tool', name: 'run_code', input: { code: 'inspect(42)', private: 'IKKE-VIS' } }

it('viser kun projektionsfelter, uden skjulte dokumenter eller referencer', () => {
  const result = JSON.stringify({ result: { inspected: [42, { private: 'IKKE-VIS' }], full_result: 'IKKE-VIS' } })
  const {container} = render(<KommandoDetalje b={{ ...base, result: result + ' (⟳ IKKE-VIS)' }} streaming={false} />)
  expect(container).toHaveTextContent('inspect(42)')
  expect(container.querySelector('pre')).toHaveTextContent('42 Struktureret værdi udeladt')
  expect(container).not.toHaveTextContent('IKKE-VIS')
  expect(container).not.toHaveTextContent('exit code')
})

it('bevarer maske og viser fejl uden rå felter', () => {
  const b = { ...base, name: 'bash', input: { command: 'TOKEN=IKKE-VIS' },
    result: JSON.stringify({ error: 'Fejl [maskeret]', private: 'IKKE-VIS', exit_code: 3 }) }
  const {container} = render(<KommandoDetalje b={b} streaming={false} />)
  expect(container).not.toHaveTextContent('IKKE-VIS')
  expect(container).toHaveTextContent('[skjult]')
  expect(container).toHaveTextContent('Fejl [maskeret]')
  expect(container).toHaveTextContent('exit code 3')
})

it('opfinder ikke succes og viser ikke ukendt delvis kode', () => {
  const {container} = render(<KommandoDetalje b={{ ...base, input: {}, partialJson: '{"code":"IKKE-VIS' }} streaming={false} />)
  expect(container).toHaveTextContent('Ukendt udfald')
  expect(container).toHaveTextContent('Intet synligt resultat')
  expect(container).not.toHaveTextContent('IKKE-VIS')
  expect(container).not.toHaveTextContent('exit code')
})

it('farver kun den maskerede tekst og bevarer indryk og linjeskift', () => {
  const b = { ...base, name: 'bash', input: {command: 'echo "hej"\n  TOKEN=IKKE-VIS\n  exit 0'} }
  const {container} = render(<KommandoDetalje b={b} streaming={false} />)
  const field = container.querySelector('.rv-kh')!
  expect(field.textContent).toBe('echo "hej"\n  TOKEN=[skjult]\n  exit 0')
  expect(field.innerHTML).not.toContain('IKKE-VIS')
  expect(field.querySelectorAll('span[style]').length).toBeGreaterThan(1)
})

it('skelner mellem tomt, manglende og ventende resultat', () => {
  const child = { id: 'one', seq: 1, tool: 'bash', detail: 'Bash', status: 'done' as const, commandPreview: 'pwd' }
  const {container, rerender} = render(<UnderkaldDetalje child={child} active={false} />)
  expect(container).toHaveTextContent('Resultatet er ikke tilgængeligt')
  rerender(<UnderkaldDetalje child={{ ...child, outputPreview: '' }} active={false} />)
  expect(container).toHaveTextContent('Tomt resultat')
  rerender(<UnderkaldDetalje child={{ ...child, status: 'running' }} active />)
  expect(container).toHaveTextContent('Kører stadig')
})

it('forklarer manglende underkald i et åbent og afsluttet program', () => {
  const view = render(<TerminalKald b={base} streaming />)
  fireEvent.click(view.getByRole('button'))
  expect(view.container).not.toHaveTextContent('Kun programmet')
  view.rerender(<TerminalKald b={{ ...base, result: 'ok' }} streaming={false} />)
  expect(view.container).toHaveTextContent('Kun programmet er registreret')
  expect(view.container.querySelectorAll('.rv-kald-trin')).toHaveLength(0)
  fireEvent.click(view.getByRole('button'))
  expect(view.container).not.toHaveTextContent('Kun programmet')
})
