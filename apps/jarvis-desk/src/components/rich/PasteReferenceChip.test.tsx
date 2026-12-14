import { StrictMode } from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { SettingsContext, type SettingsContextValue } from '../../contexts/SettingsContext'
import { resolvePaste } from '../../lib/pasteResolution'
import { PasteReferenceChip } from './PasteReferenceChip'

vi.mock('../../lib/pasteResolution', () => ({ resolvePaste: vi.fn() }))
const config = { apiBaseUrl: 'https://paste.example', authToken: 'test-owner' }
const context = (user: string): SettingsContextValue => ({
  auth: { user_id: user, display_name: user, role: 'member' },
  settings: null, isConfigured: true, update: async () => {},
})
beforeEach(() => vi.mocked(resolvePaste).mockReset())
const open = () => fireEvent.click(screen.getByRole('button', { name: /Indsat tekst/ }))
const result = (text: string) => ({ text, source: 'server' as const })

describe('paste display lifetime', () => {
  it.each(['credential', 'server', 'reference', 'account'] as const)('drops already displayed content when %s changes', async (change) => {
    vi.mocked(resolvePaste).mockResolvedValue(result('old-private-fixture'))
    const view = (changed: boolean) => <SettingsContext.Provider value={context(changed && change === 'account' ? 'b' : 'a')}>
      <PasteReferenceChip pasteId={changed && change === 'reference' ? 'new' : 'old'} lineCount={30}
        config={{ ...config, ...(changed && change === 'credential' ? { authToken: 'test-other' } : {}),
          ...(changed && change === 'server' ? { apiBaseUrl: 'https://other.example' } : {}) }} />
    </SettingsContext.Provider>
    const { rerender } = render(view(false))
    open()
    expect(await screen.findByText('old-private-fixture')).toBeInTheDocument()
    rerender(view(true))
    expect(screen.queryByText('old-private-fixture')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Indsat tekst/ })).toHaveAttribute('aria-expanded', 'false')
    vi.mocked(resolvePaste).mockResolvedValue(result('new-fixture'))
    open()
    expect(await screen.findByText('new-fixture')).toBeInTheDocument()
    expect(resolvePaste).toHaveBeenCalledTimes(2)
  })

  it('ignores a previous identity response arriving after the new response', async () => {
    let release!: (value: ReturnType<typeof result>) => void
    vi.mocked(resolvePaste).mockReturnValueOnce(new Promise((resolve) => { release = resolve }))
      .mockResolvedValueOnce(result('new-fixture'))
    const { rerender } = render(<PasteReferenceChip pasteId="p" lineCount={30} config={config} />)
    open()
    rerender(<PasteReferenceChip pasteId="p" lineCount={30} config={{ ...config, authToken: 'test-other' }} />)
    open()
    expect(await screen.findByText('new-fixture')).toBeInTheDocument()
    await act(async () => { release(result('old-private-fixture')) })
    expect(screen.queryByText('old-private-fixture')).not.toBeInTheDocument()
    expect(screen.getByText('new-fixture')).toBeInTheDocument()
  })

  it('loads after StrictMode effect setup-cleanup-setup', async () => {
    vi.mocked(resolvePaste).mockResolvedValue(result('strict-fixture'))
    render(<StrictMode><PasteReferenceChip pasteId="p" lineCount={30} config={config} /></StrictMode>)
    open()
    expect(await screen.findByText('strict-fixture')).toBeInTheDocument()
  })

  it('keeps folding local to the same identity across equivalent config objects', async () => {
    vi.mocked(resolvePaste).mockResolvedValue(result('cached-fixture'))
    const { rerender } = render(<PasteReferenceChip pasteId="p" lineCount={30} config={config} />)
    open()
    expect(await screen.findByText('cached-fixture')).toBeInTheDocument()
    rerender(<PasteReferenceChip pasteId="p" lineCount={30} config={{ ...config }} />)
    open()
    expect(screen.queryByText('cached-fixture')).not.toBeInTheDocument()
    open()
    expect(screen.getByText('cached-fixture')).toBeInTheDocument()
    expect(resolvePaste).toHaveBeenCalledTimes(1)
  })
})
