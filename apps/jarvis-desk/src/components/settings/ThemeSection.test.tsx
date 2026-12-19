import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'

const setPreference = vi.fn()
const setMessageReactionsEnabled = vi.fn()
const setReactionLearningEnabled = vi.fn()
vi.mock('../../hooks/useChatFlow', () => ({
  useChatFlow: () => ({
    state: { preference: 'living', message_reactions_enabled: true, reaction_learning_enabled: false },
    setPreference,
    setMessageReactionsEnabled,
    setReactionLearningEnabled,
  }),
}))

const saveTheme = vi.fn()
const saveAccent = vi.fn()
const applyTheme = vi.fn()
vi.mock('../../lib/themeStore', () => ({
  ACCENTS: [
    { name: 'gron', label: 'Grøn', color: '#6EE7A8' },
    { name: 'teal', label: 'Teal', color: '#3FC7B4' },
    { name: 'lilla', label: 'Lilla', color: '#A07FEB' },
    { name: 'rav', label: 'Rav', color: '#E8A33D' },
    { name: 'bla', label: 'Blå', color: '#5B8DEF' },
    { name: 'rose', label: 'Rosa', color: '#F4849B' },
  ],
  loadAccent: () => 'gron',
  loadTheme: () => 'dark',
  saveAccent: (...a: unknown[]) => saveAccent(...a),
  saveTheme: (...a: unknown[]) => saveTheme(...a),
  applyTheme: (...a: unknown[]) => applyTheme(...a),
}))

import { ThemeSection } from './ThemeSection'

describe('ThemeSection', () => {
  beforeEach(() => {
    saveTheme.mockClear(); saveAccent.mockClear(); applyTheme.mockClear(); setPreference.mockClear()
    setMessageReactionsEnabled.mockClear(); setReactionLearningEnabled.mockClear()
  })

  it('valg af Lyst gemmer og anvender temaet', () => {
    render(<ThemeSection />)
    fireEvent.click(screen.getByRole('button', { name: /lyst/i }))
    expect(saveTheme).toHaveBeenCalledWith('light')
    expect(applyTheme).toHaveBeenCalledWith('light', 'gron')
  })

  it('viser APKens seks accentfamilier og anvender dem uafhængigt af lys/mørk', () => {
    render(<ThemeSection />)
    expect(screen.getByRole('group', { name: 'Accentfarve' }).querySelectorAll('.accent-btn')).toHaveLength(6)
    fireEvent.click(screen.getByRole('button', { name: 'Lilla' }))
    expect(saveAccent).toHaveBeenCalledWith('lilla')
    expect(applyTheme).toHaveBeenCalledWith('dark', 'lilla')
  })

  it('markerer det aktive tema', () => {
    const { container } = render(<ThemeSection />)
    // default = dark → Mørkt-knappen aktiv
    const active = container.querySelector('.theme-btn.active')
    expect(active?.textContent).toMatch(/mørkt/i)
  })

  it('tilbyder ikke alternative arbejdsvisninger eller en kontakt til jævn streaming', () => {
    render(<ThemeSection />)
    expect(screen.queryByRole('checkbox', { name: /rækkevisning/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: /jævn tekststrøm/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('radio', { name: /levende|rolig|adaptiv/i })).not.toBeInTheDocument()
  })

  it('keeps visible reactions and learning as separate user controls', () => {
    render(<ThemeSection />)
    const visual = screen.getByRole('checkbox', { name: /vis emoji-reaktioner/i })
    const learning = screen.getByRole('checkbox', { name: /brug mine reaktioner som feedback/i })
    expect(visual).toBeChecked()
    expect(learning).not.toBeChecked()
    fireEvent.click(visual)
    fireEvent.click(learning)
    expect(setMessageReactionsEnabled).toHaveBeenCalledWith(false)
    expect(setReactionLearningEnabled).toHaveBeenCalledWith(true)
  })
})
