import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MessageRow } from './MessageRow'

vi.mock('./ChatFlowPresentation', () => ({
  ChatFlowPresentation: () => <div data-testid="faelles-arbejdspraesentation" />,
}))

afterEach(() => { cleanup(); localStorage.removeItem('jarvis-desk:raekkevisning') })

describe('én arbejdspræsentation for begge modes', () => {
  it.each(['chat', 'code'] as const)('bruger den fælles renderer i %s', (presentation) => {
    render(<MessageRow role="assistant" presentation={presentation} density="full" streaming={false}
      blocks={[{ type: 'text', text: 'Svar' }]} />)
    expect(screen.getByTestId('faelles-arbejdspraesentation')).toBeInTheDocument()
  })

  it.each(['0', '1'])('ignorerer et gammelt layoutvalg (%s)', (gammeltValg) => {
    localStorage.setItem('jarvis-desk:raekkevisning', gammeltValg)
    render(<MessageRow role="assistant" presentation="code" density="full" streaming={false}
      blocks={[{ type: 'text', text: 'Svar' }]} />)
    expect(screen.getByTestId('faelles-arbejdspraesentation')).toBeInTheDocument()
  })

})
