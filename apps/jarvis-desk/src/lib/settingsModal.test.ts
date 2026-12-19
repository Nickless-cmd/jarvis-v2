import { describe, expect, it, vi } from 'vitest'
import { isSettingsZone, onOpenSettingsModal, openSettingsModal, resolveSettingsZone } from './settingsModal'

describe('settingsModal', () => {
  it('maps legacy zones and rejects workspace zones', () => {
    expect(resolveSettingsZone(' appearance ')).toEqual({ category: 'general', focusSection: 'appearance' })
    expect(resolveSettingsZone('hooks')).toEqual({ category: 'runtime', focusSection: 'toolHooks' })
    expect(isSettingsZone('mc')).toBe(false); expect(resolveSettingsZone('')).toBeNull()
  })
  it('defaults unknown opens to general and isolates throwing listeners', () => {
    const bad = onOpenSettingsModal(() => { throw new Error('x') }); const listener = vi.fn(); const off = onOpenSettingsModal(listener)
    openSettingsModal('unknown'); expect(listener).toHaveBeenCalledWith({ category: 'general' })
    bad(); off()
  })
})
