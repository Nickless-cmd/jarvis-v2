import { act, fireEvent, render, screen, renderHook } from '@testing-library/react'
import { it, expect, vi } from 'vitest'
import { EnvironmentTasks } from './EnvironmentTasks'
import { EnvironmentSources } from './EnvironmentSources'
import { environmentScope, useEnvironmentFolds } from './useEnvironmentFolds'
import type { SideTask } from '../../lib/sideTasksApi'

it('opens all 30, filters by title, status and ID, preserves the selection on refresh', () => {
  const open = vi.fn()
  const tasks = Array.from({ length: 30 }, (_, n) => ({
    side_task_id: 'side-' + n, title: 'Undersøgelse ' + n, status: n === 23 ? 'failed' : 'queued',
  } as SideTask))
  const list = (items: SideTask[]) => <EnvironmentTasks tasks={items}
    renderRow={t => <li key={t.side_task_id}><button onClick={() => open(t.side_task_id)}>{t.title}</button></li>} />
  const { rerender } = render(list(tasks))
  expect(screen.getAllByRole('listitem')).toHaveLength(5)
  fireEvent.click(screen.getByText('Vis alle 30'))
  expect(screen.getAllByRole('listitem')).toHaveLength(30)
  const search = screen.getByRole('searchbox')
  fireEvent.change(search, { target: { value: 'undersøgelse 2' } })
  expect(screen.getAllByRole('listitem')).toHaveLength(11)
  fireEvent.change(screen.getByRole('combobox'), { target: { value: 'failed' } })
  expect(screen.getAllByRole('listitem')).toHaveLength(1)
  fireEvent.click(screen.getByText('Undersøgelse 23'))
  expect(open).toHaveBeenCalledWith('side-23')
  rerender(list(tasks.slice(1)))
  expect(search).toHaveValue('undersøgelse 2')
  fireEvent.change(search, { target: { value: 'side-23' } })
  expect(screen.getByText('1 af 29')).toBeInTheDocument()
})

it('keeps pages on the same host distinct and copies the precise URL', async () => {
  const open = vi.fn(), copy = vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: copy } })
  const sources = ['one','two'].map(page => ({
    domaene: 'docs.example', url: 'https://docs.example/' + page, origin: 'assistant_text' as const,
  }))
  render(<EnvironmentSources sources={sources} open={open} />)
  fireEvent.click(screen.getByText('docs.example · 2'))
  fireEvent.click(screen.getByText('https://docs.example/two'))
  expect(open).toHaveBeenCalledWith(sources[1])
  fireEvent.click(screen.getByLabelText('Kopiér https://docs.example/two'))
  expect(await screen.findByText('Link kopieret')).toBeInTheDocument()
  expect(copy).toHaveBeenCalledWith(sources[1]!.url)
})

it('persists section and subsection independently per account and mode', () => {
  const mount = (user: string, mode: 'chat' | 'code') =>
    renderHook(() => useEnvironmentFolds(environmentScope('https://example.test', user, mode)))
  const first = mount('owner', 'chat')
  act(() => first.result.current.toggle('context'))
  act(() => first.result.current.toggle('sources'))
  first.unmount()
  expect(mount('owner', 'code').result.current.read('context')).toBe(false)
  expect(mount('other', 'chat').result.current.read('context')).toBe(false)
  const restored = mount('owner', 'chat')
  expect(restored.result.current.read('context')).toBe(true)
  expect(restored.result.current.read('sources')).toBe(true)
  expect(restored.result.current.read('files')).toBe(false)
})

it('keeps the most recent folds when a new session mounts before the previous panel cleans up', () => {
  const scope = environmentScope('https://example.test', 'rapid-switch', 'chat')
  function Panel() {
    const folds = useEnvironmentFolds(scope)
    return <button aria-expanded={folds.read('context')} onClick={() => {
      folds.toggle('context')
      folds.toggle('files')
    }}>{folds.read('files') ? 'Filer åbne' : 'Filer lukket'}</button>
  }
  const { rerender } = render(<Panel key="A" />)
  fireEvent.click(screen.getByText('Filer lukket'))
  rerender(<Panel key="B" />)
  expect(screen.getByRole('button')).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByText('Filer åbne')).toBeVisible()
  fireEvent.click(screen.getByText('Filer åbne'))
  rerender(<Panel key="A" />)
  expect(screen.getByRole('button')).toHaveAttribute('aria-expanded', 'false')
  expect(screen.getByText('Filer lukket')).toBeVisible()
})
