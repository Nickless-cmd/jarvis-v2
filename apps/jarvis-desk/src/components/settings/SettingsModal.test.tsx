import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { SettingsModal } from './SettingsModal'
import { HooksSection } from './HooksSection'
import { onOpenSettingsModal, resolveSettingsZone, type SettingsOpenTarget } from '../../lib/settingsModal'
import { getToolHookLog, getToolHooks } from '../../lib/toolHooksApi'

vi.mock('../../hooks/useSettings', () => ({
  useSettings: () => ({
    settings: {
      apiBaseUrl: 'http://x',
      authToken: 't',
      theme: 'dark',
      defaultModel: 'deepseek-v4-flash',
      defaultThinking: 'think',
      trustDefault: 'ask',
    },
    auth: { role: 'owner', display_name: 'Bjørn' },
    update: vi.fn(),
  }),
}))

vi.mock('../../hooks/useChatFlow', () => ({
  useChatFlow: () => ({
    state: { preference: 'adaptive' },
    setPreference: vi.fn(),
  }),
}))

vi.mock('../../lib/coworkApi', async (orig) => ({
  ...(await orig<typeof import('../../lib/coworkApi')>()),
  getAccountMe: vi.fn().mockResolvedValue({
    user_id: 'u1', email: 'bjorn@x.dk', email_verified: true, language: 'da', role: 'owner', tier: 'owner',
  }),
  getAccountQuota: vi.fn().mockResolvedValue({ tier: 'owner', items: [] }),
  getAccountPermissions: vi.fn().mockResolvedValue({ role: 'owner', computer_use_enabled: false, modes: [] }),
  getAccountMemory: vi.fn().mockResolvedValue({ memory_md: '', user_md: '', recent_sensory: [], brain_count: 0 }),
  getJarvisOverview: vi.fn().mockResolvedValue({ lanes: [], visible_options: [] }),
  getAccountMcp: vi.fn().mockResolvedValue([]),
  getMcpTrust: vi.fn().mockResolvedValue({ servere: [] }),
  getMcpCatalog: vi.fn().mockResolvedValue([]),
  getAccountApps: vi.fn().mockResolvedValue([]),
  getRuntimeSwitches: vi.fn().mockResolvedValue({
    bash_sandbox: { tændt: false, bwrap_findes: true, aktiv: false, note: 'slukket (standard)' },
    env_block: { tændt: true },
  }),
}))

vi.mock('../../lib/toolHooksApi', () => ({
  getToolHooks: vi.fn().mockResolvedValue({
    enabled: true,
    config: '/runtime/tool_hooks.json',
    config_findes: true,
    hooks: [{ name: 'audit', match: '.*', before: false, after: true, timeout_s: 5, active: true }],
    log: { path: '/runtime/tool_hooks.jsonl', exists: true, size_bytes: 512, rotated: false, rotated_path: '' },
  }),
  getToolHookLog: vi.fn().mockResolvedValue({
    entries: [],
    coverage_24h: { confined: 2, fail_open: 0, non_shell: 1 },
    invalid_lines: 0,
    log: { path: '/runtime/tool_hooks.jsonl', exists: true, size_bytes: 512, rotated: false, rotated_path: '' },
  }),
  reloadToolHooks: vi.fn().mockResolvedValue({}),
  getToolHookConfig: vi.fn().mockResolvedValue({ enabled: true, hooks: [] }),
  validateToolHooks: vi.fn().mockResolvedValue({ ok: true }),
  saveToolHooks: vi.fn().mockResolvedValue({}),
}))

vi.mock('./TotpSetup', () => ({ TotpSetup: () => <div>totp</div> }))
vi.mock('./PluginsPanel', () => ({ PluginsPanel: () => <div>plugins</div> }))
vi.mock('./NotificationsSection', () => ({ NotificationsSection: () => <div>notifications-section</div> }))
vi.mock('../cowork/MarketplacePane', () => ({ MarketplacePane: () => <div>marketplace-pane</div> }))

const cfg = { apiBaseUrl: 'http://x', authToken: 't' }

describe('SettingsModal', () => {
  it('viser alle 6 kategorier for owner og skifter kategori inde i modalen', async () => {
    render(<SettingsModal role="owner" config={cfg} onClose={vi.fn()} />)
    const dialog = screen.getByRole('dialog', { name: 'Indstillinger' })
    expect(dialog).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Generelt', level: 1 })).toBeInTheDocument()

    // Skift til Konto og sikkerhed
    fireEvent.click(screen.getByRole('button', { name: 'Konto og sikkerhed' }))
    expect(screen.getByRole('heading', { name: 'Konto og sikkerhed', level: 1 })).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('bjorn@x.dk')).toBeInTheDocument())

    // Skift til Værktøjer og forbindelser
    fireEvent.click(screen.getByRole('button', { name: 'Værktøjer og forbindelser' }))
    expect(screen.getByRole('heading', { name: 'Værktøjer og forbindelser', level: 1 })).toBeInTheDocument()
    expect(screen.getByText('marketplace-pane')).toBeInTheDocument()

    // Skift til Runtime og hooks (owner-only)
    fireEvent.click(screen.getByRole('button', { name: 'Runtime og hooks' }))
    expect(screen.getByRole('heading', { name: 'Runtime og hooks', level: 1 })).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText(/Begræns terminalkommandoer med en sandkasse/i)).toBeInTheDocument())
    expect(screen.getByRole('button', { name: /Rediger regler/i })).toBeInTheDocument()

    // Skift til Forbindelse og om
    fireEvent.click(screen.getByRole('button', { name: 'Forbindelse og om' }))
    expect(screen.getByRole('heading', { name: 'Forbindelse og om', level: 1 })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Tastaturgenveje', level: 2 })).toBeInTheDocument()
  })

  it('skjuler owner-only kategorier for member og falder tilbage til Generelt', () => {
    render(<SettingsModal role="member" initialCategory="runtime" config={cfg} onClose={vi.fn()} />)
    expect(screen.queryByRole('button', { name: 'Runtime og hooks' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Generelt', level: 1 })).toBeInTheDocument()
  })

  it('lukker på luk-knap og Escape uden at lade Escape boble til window', () => {
    const onClose = vi.fn()
    const windowEsc = vi.fn()
    window.addEventListener('keydown', windowEsc)

    render(<SettingsModal role="owner" config={cfg} onClose={onClose} />)
    const dialog = screen.getByRole('dialog', { name: 'Indstillinger' })

    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(windowEsc).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: 'Luk indstillinger' }))
    expect(onClose).toHaveBeenCalledTimes(1)

    window.removeEventListener('keydown', windowEsc)
  })
})

describe('HooksSection adskillelse (observe vs config)', () => {
  it('observe-tilstand skjuler regel-editor og linker til Indstillinger', async () => {
    let opened: SettingsOpenTarget | null = null
    const off = onOpenSettingsModal((t) => { opened = t })

    render(<HooksSection config={cfg} mode="observe" />)
    await waitFor(() => expect(screen.getByText(/2 indespærret/i)).toBeInTheDocument())
    expect(screen.queryByRole('button', { name: /^Rediger regler$/i })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Rediger regler i Indstillinger/i }))
    expect(opened).toEqual({ category: 'runtime', focusSection: 'toolHooks' })
    off()
  })

  it('config-tilstand henter ikke hændelsesloggen men viser regel-editoren', async () => {
    vi.mocked(getToolHooks).mockClear()
    vi.mocked(getToolHookLog).mockClear()

    render(<HooksSection config={cfg} mode="config" />)
    expect(await screen.findByRole('button', { name: /Rediger regler/i })).toBeInTheDocument()
    expect(screen.queryByText(/Sandbox-dækning/i)).not.toBeInTheDocument()
    expect(getToolHooks).toHaveBeenCalledTimes(1)
    expect(getToolHookLog).not.toHaveBeenCalled()
  })
})

describe('resolveSettingsZone', () => {
  it('mapper alle legacy settings-id til rigtig kategori og focusSection', () => {
    expect(resolveSettingsZone('settings')).toEqual({ category: 'general' })
    expect(resolveSettingsZone('notifications')).toEqual({ category: 'general', focusSection: 'notifications' })
    expect(resolveSettingsZone('location')).toEqual({ category: 'general', focusSection: 'location' })
    expect(resolveSettingsZone('privacy')).toEqual({ category: 'account', focusSection: 'privacy' })
    expect(resolveSettingsZone('marketplace')).toEqual({ category: 'integrations', focusSection: 'marketplace' })
    expect(resolveSettingsZone('memory')).toEqual({ category: 'jarvis', focusSection: 'memory' })
    expect(resolveSettingsZone('toolHooks')).toEqual({ category: 'runtime', focusSection: 'toolHooks' })
    expect(resolveSettingsZone('about')).toEqual({ category: 'about' })
    expect(resolveSettingsZone('mc')).toBeNull()
    expect(resolveSettingsZone('notifikationer')).toBeNull()
    expect(resolveSettingsZone('workspace')).toBeNull()
    expect(resolveSettingsZone('system')).toBeNull()
  })
})
