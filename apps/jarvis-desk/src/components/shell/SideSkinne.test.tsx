import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SideSkinne } from './SideSkinne'

describe('SideSkinne', () => {
  it('folder sektioner uafhængigt ud og ind og monterer deres indhold', () => {
    render(
      <SideSkinne
        miljoe={<div>Miljøindhold</div>}
        baggrund={<div>Baggrundsindhold</div>}
        aendringer={<div>Ændringsindhold</div>}
      />,
    )

    expect(screen.getByText('Miljøindhold')).toBeInTheDocument()
    expect(screen.getByText('Baggrundsindhold')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Miljø/ }))
    expect(screen.queryByText('Miljøindhold')).not.toBeInTheDocument()
    expect(screen.getByText('Baggrundsindhold')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Miljø/ }))
    expect(screen.getByText('Miljøindhold')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Baggrund/ }))
    expect(screen.queryByText('Baggrundsindhold')).not.toBeInTheDocument()
    expect(screen.getByText('Miljøindhold')).toBeInTheDocument()
  })
})
