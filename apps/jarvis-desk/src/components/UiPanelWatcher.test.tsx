import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { PanelProvider } from '../contexts/PanelContext'
import { usePanel } from '../hooks/usePanel'
import { UiPanelWatcher } from './UiPanelWatcher'
import { onOpenSettingsModal, type SettingsOpenTarget } from '../lib/settingsModal'

const pending: unknown[] = []
vi.mock('../lib/coworkApi', () => ({
  getUiPanelPending: () => Promise.resolve(pending.splice(0, pending.length)),
  ackUiPanel: () => Promise.resolve(),
}))

let panelRef: ReturnType<typeof usePanel> | null = null
function Probe() { panelRef = usePanel(); return null }
const wrap = (ui: ReactNode) => render(<PanelProvider defaultWidth={400}><Probe />{ui}</PanelProvider>)
const cfg = { apiBaseUrl: 'http://t', authToken: 't' }

describe('UiPanelWatcher', () => {
  beforeEach(() => { panelRef = null; pending.length = 0 })

  it('close-request calls panel.close()', async () => {
    pending.push({ id: 'p1', panel: 'preview', action: 'open', session_id: '', detail: 'x', status: 'pending', created_at: '' })
    wrap(<UiPanelWatcher config={cfg} setSurface={vi.fn()} />)
    await waitFor(() => expect(panelRef?.open).toBe(true))
    pending.push({ id: 'p2', panel: 'preview', action: 'close', session_id: '', detail: '', status: 'pending', created_at: '' })
    // watcheren poller hvert 4000ms → giv close-ticket tid til at blive fanget.
    await waitFor(() => expect(panelRef?.open).toBe(false), { timeout: 6000 })
  })

  it('preview med en filsti i detail → åbner filen (kind=file)', async () => {
    pending.push({ id: 'f1', panel: 'preview', action: 'open', session_id: '', detail: 'docs/spec.md', status: 'pending', created_at: '' })
    wrap(<UiPanelWatcher config={cfg} setSurface={vi.fn()} />)
    await waitFor(() => expect(panelRef?.target?.type).toBe('artifact'))
    expect(panelRef?.target?.type === 'artifact' ? panelRef.target.artifact.kind : undefined).toBe('file')
    expect(panelRef?.target?.type === 'artifact' ? panelRef.target.artifact.filePath : undefined).toBe('docs/spec.md')
  })

  it('preview med en note i detail → markdown (ikke fil)', async () => {
    pending.push({ id: 'n1', panel: 'preview', action: 'open', session_id: '', detail: 'her er resultatet', status: 'pending', created_at: '' })
    wrap(<UiPanelWatcher config={cfg} setSurface={vi.fn()} />)
    await waitFor(() => expect(panelRef?.target?.type).toBe('artifact'))
    expect(panelRef?.target?.type === 'artifact' ? panelRef.target.artifact.kind : undefined).toBe('markdown')
  })

  it('panel=settings → åbner den selvstændige indstillingsmodal uden at skifte til cowork', async () => {
    const surfaces: string[] = []
    let opened: SettingsOpenTarget | null = null
    const off = onOpenSettingsModal((target) => { opened = target })
    pending.push({ id: 'st1', panel: 'settings', action: 'open', session_id: '', detail: '', status: 'pending', created_at: '' })
    wrap(<UiPanelWatcher config={cfg} setSurface={(s) => surfaces.push(s)} />)
    await waitFor(() => expect(opened).toEqual({ category: 'general' }))
    expect(surfaces).not.toContain('cowork')
    off()
  })

  it('panel=settings med detail=privacy → åbner modalen direkte på konto/privatliv', async () => {
    let opened: SettingsOpenTarget | null = null
    const off = onOpenSettingsModal((target) => { opened = target })
    pending.push({ id: 'st2', panel: 'settings', action: 'open', session_id: '', detail: 'privacy', status: 'pending', created_at: '' })
    wrap(<UiPanelWatcher config={cfg} setSurface={vi.fn()} />)
    await waitFor(() => expect(opened).toEqual({ category: 'account', focusSection: 'privacy' }))
    off()
  })
})
