import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { InspectorPanel } from './InspectorPanel'
import { PanelProvider } from '../../contexts/PanelContext'
import { usePanel } from '../../hooks/usePanel'

function InspectorFixture() {
  const panel = usePanel()
  return <>
    <button onClick={() => panel.openTarget({ type: 'tool', tool: {
      id: 'tool1', name: 'web_search', input: {}, status: 'done',
      result: 'https://docs.example.com/a ' + 'tekst '.repeat(2400) + 'slutbevis',
    } })}>Start</button>
    <InspectorPanel target={panel.target} trail={panel.trail} page={panel.page} canGoBack={panel.canGoBack}
      onBack={panel.back} onClose={panel.close} onOpenTarget={panel.openTarget} />
  </>
}

it('bevarer udvidelse, scroll og fokus gennem kald → kilde → kald og to skridt tilbage', async () => {
  render(<PanelProvider defaultWidth={450}><InspectorFixture /></PanelProvider>)
  const click = async (name: string) => userEvent.click(screen.getByRole('button', { name }))
  await click('Start')
  await click('Vis hele resultatet')
  const link = screen.getByRole('button', { name: 'docs.example.com' })
  const body = link.closest('.inspector-body')!
  body.scrollTop = 90
  await userEvent.click(link)
  await click('Vis tool-resultat')
  expect(screen.getByRole('button', { name: 'Vis hele resultatet' })).toBeVisible()
  await click('Tilbage')
  expect(screen.getByRole('button', { name: 'Vis tool-resultat' })).toHaveFocus()
  await click('Tilbage')
  expect(link).toHaveFocus()
  expect(body.scrollTop).toBe(90)
  expect(screen.getByText(/slutbevis/)).toBeVisible()
  await click('Start')
  expect(screen.queryByText(/slutbevis/)).toBeNull()
})

describe('InspectorPanel', () => {
  it('renderer artifact gennem den fælles shell', () => {
    render(<InspectorPanel
      target={{ type: 'artifact', artifact: { kind: 'markdown', title: 'Min spec', content: '# Hej' } }}
      canGoBack={false} onBack={() => {}} onClose={() => {}} onOpenTarget={() => {}}
    />)
    expect(screen.getByText('Min spec')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Hej' })).toBeInTheDocument()
  })

  it('viser tilbage til Miljø for et tool-target', async () => {
    const back = vi.fn()
    render(<InspectorPanel
      target={{ type: 'tool', tool: { id: 't1', name: 'web_search', input: {}, status: 'done' } }}
      canGoBack={false} onBack={back} onClose={() => {}} onOpenTarget={() => {}}
    />)
    await userEvent.click(screen.getByRole('button', { name: 'Tilbage til Miljø' }))
    expect(back).toHaveBeenCalledOnce()
  })
})

describe('InspectorPanel — tilbage-knappens destination', () => {
  const source = {
    url: 'https://docs.example.com/a', domaene: 'docs.example.com', origin: 'tool_result' as const,
  }
  it('siger «Tilbage til Miljø» når der ikke er en historik at gå til', () => {
    render(<InspectorPanel target={{ type: 'source', source }} canGoBack={false}
      onBack={() => {}} onClose={() => {}} onOpenTarget={() => {}} />)
    expect(screen.getByRole('button', { name: 'Tilbage til Miljø' })).toBeInTheDocument()
  })
  it('siger bare «Tilbage» når den går til det forrige panel', () => {
    // Fra en kilde aabnet FRA et tool gaar knappen til tool-resultatet.
    // «Tilbage til Miljø» ville laese en forkert destination op.
    render(<InspectorPanel target={{ type: 'source', source }} canGoBack
      onBack={() => {}} onClose={() => {}} onOpenTarget={() => {}} />)
    expect(screen.getByRole('button', { name: 'Tilbage' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Tilbage til Miljø' })).not.toBeInTheDocument()
  })
})
