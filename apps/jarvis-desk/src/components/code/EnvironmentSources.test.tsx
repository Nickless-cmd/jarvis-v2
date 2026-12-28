import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { linkKey, type SourceRequest } from '../../contexts/SourceLibrary'
import { EnvironmentSources } from './EnvironmentSources'
import { environmentScope } from './useEnvironmentFolds'

const pages = (domaene: string, count = 2) => Array.from({ length: count }, (_, i) => ({
  domaene, url: 'https://' + domaene + '/private/' + i, origin: 'assistant_text' as const,
}))
const a = pages('alpha.test')
const b = pages('beta.test')
const chat = environmentScope('https://example.test', 'a', 'chat')
const view = (scope = chat, sources = [...a, ...b], request?: SourceRequest) =>
  <EnvironmentSources sources={sources} preferenceScope={scope} open={vi.fn()} request={request} />
const summary = (label = 'alpha.test · 2') => screen.getByText(label)
const group = (label?: string) => summary(label).closest('details')

it('remembers explicit choices across remount, count changes and missing groups per account and mode', () => {
  localStorage.clear()
  const first = render(view())
  fireEvent.click(summary())
  expect(group()).toHaveAttribute('open')
  first.unmount()
  const next = render(view(chat, [...b, ...pages('alpha.test', 3)]))
  expect(group('alpha.test · 3')).toHaveAttribute('open')
  expect(group('beta.test · 2')).not.toHaveAttribute('open')
  next.rerender(view(chat, b))
  next.rerender(view(environmentScope('https://example.test', 'a', 'code')))
  expect(group()).not.toHaveAttribute('open')
  next.rerender(view(environmentScope('https://example.test', 'b', 'chat')))
  expect(group()).not.toHaveAttribute('open')
  next.rerender(view())
  expect(group()).toHaveAttribute('open')
  expect(JSON.stringify(localStorage)).not.toMatch(/alpha\.test|private/)
  fireEvent.click(summary())
  next.unmount()
  render(view())
  expect(group()).not.toHaveAttribute('open')
})

it('reveals an exact library hit when it arrives, without saving it or undoing manual collapse', async () => {
  localStorage.clear()
  const request: SourceRequest = { kind: 'web', key: linkKey(a[1]!), session: 's' }
  const { rerender } = render(view(chat, b, request))
  rerender(view(chat, a, request))
  await waitFor(() => expect(screen.getByTitle(a[1]!.url)).toHaveFocus())
  expect(group()).toHaveAttribute('open')
  expect(localStorage.length).toBe(0)
  fireEvent.click(summary())
  rerender(view(chat, [...a, ...b], request))
  expect(group()).not.toHaveAttribute('open')
  rerender(view(chat, [...a, ...b], { ...request }))
  expect(group()).toHaveAttribute('open')
  rerender(view())
  expect(group()).not.toHaveAttribute('open')
})
