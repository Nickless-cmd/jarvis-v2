import { describe, it, expect } from 'vitest'
import { COWORK_ZONES, emitZone, normalizeZone, onZone } from './coworkZone'
import { onOpenSettingsModal } from './settingsModal'

describe('coworkZone', () => {
  it('viser kun operationelle arbejds- og systemzoner uden indstillinger', () => {
    // `notifikationer` (25/10-2026) er ikke en indstillings-side men et
    // ARKIV: feedet i sidebaren viser kun de nyeste 12, og uden denne flade
    // var historikken utilgaengelig fra det sted hvor man opdager at man
    // mangler den. Den ligger derfor som sin egen destination.
    expect(COWORK_ZONES.map((z) => z.id)).toEqual([
      'mc', 'workspace', 'opgaver', 'rutiner', 'agentPool', 'notifikationer',
      'capacity', 'system',
    ])
    expect(COWORK_ZONES.filter((z) => z.group === 'Arbejde')).toHaveLength(6)
    expect(COWORK_ZONES.filter((z) => z.group === 'System')).toHaveLength(2)
    expect(COWORK_ZONES.filter((z) => z.group === 'Indstillinger')).toHaveLength(0)
  })

  it('bevarer gamle zonekald ved at normalisere dem til deres kategori', () => {
    expect(normalizeZone('marketplace')).toBe('integrations')
    expect(normalizeZone('providers')).toBe('capacity')
    expect(normalizeZone('location')).toBe('general')
    expect(normalizeZone('notifications')).toBe('general')
    expect(normalizeZone('privacy')).toBe('account')
    expect(normalizeZone('memory')).toBe('jarvis')
    expect(normalizeZone('central')).toBe('system')
    expect(normalizeZone('settings')).toBe('general')
  })

  it('hver zone har label + icon', () => {
    for (const z of COWORK_ZONES) {
      expect(z.label.length).toBeGreaterThan(0)
      expect(z.icon.length).toBeGreaterThan(0)
    }
  })

  it('emitZone når en lytter for arbejdszoner', () => {
    let seen = ''
    const off = onZone((z) => { seen = z })
    emitZone('capacity')
    expect(seen).toBe('capacity')
    off()
  })

  it('emitZone for indstillings- og legacy-zoner åbner settings-modalen uden at skifte arbejdszone', () => {
    let zoneSeen = ''
    let modalTarget: { category: string; focusSection?: string } | null = null
    const offZone = onZone((z) => { zoneSeen = z })
    const offModal = onOpenSettingsModal((target) => { modalTarget = target })

    emitZone('marketplace')
    expect(zoneSeen).toBe('')
    expect(modalTarget).toEqual({ category: 'integrations', focusSection: 'marketplace' })

    emitZone('notifications')
    expect(modalTarget).toEqual({ category: 'general', focusSection: 'notifications' })

    emitZone('privacy')
    expect(modalTarget).toEqual({ category: 'account', focusSection: 'privacy' })

    emitZone('settings')
    expect(modalTarget).toEqual({ category: 'general' })

    offZone()
    offModal()
  })
})
