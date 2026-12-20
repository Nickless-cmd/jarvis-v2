import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'

const stream = { status: 'idle', activeModel: 'm', activeLane: 'primary', catalogMode: null as 'cards' | 'text' | null }
vi.mock('../../hooks/useStream', () => ({ useStream: () => stream }))
vi.mock('../../hooks/useOnline', () => ({ useOnline: () => true }))

import { StatusBar } from './StatusBar'

describe('StatusBar — katalog-fallback (række 05)', () => {
  it('viser tekst-tilstand når serveren svarer mode=text', () => {
    stream.catalogMode = 'text'
    render(<StatusBar model="m" sessionId="s1" />)
    expect(screen.getByText(/tekst-tilstand/)).toBeTruthy()
  })
  it.each([null, 'cards'] as const)('viser intet ved %s', (mode) => {
    stream.catalogMode = mode
    render(<StatusBar model="m" sessionId="s1" />)
    expect(screen.queryByText(/tekst-tilstand/)).toBeNull()
  })
})
