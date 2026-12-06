import { beforeEach, describe, it, expect } from 'vitest'
import { render } from '@testing-library/react'
import { act } from 'react'
import { CoworkZones } from './CoworkZones'
import { emitZone } from '../../lib/coworkZone'

describe('CoworkZones', () => {
  beforeEach(() => emitZone('mc'))
  it('har ingen intern rail (ét panel — zone styres fra Sidebar)', () => {
    const { container } = render(<CoworkZones>{(z) => <div>{z}</div>}</CoworkZones>)
    expect(container.querySelector('.cowork-rail')).toBeNull()
  })

  it('viser mc-zonen som default', () => {
    const { getByText } = render(<CoworkZones>{(z) => <div>zone:{z}</div>}</CoworkZones>)
    expect(getByText('zone:mc')).toBeInTheDocument()
  })

  it('skifter zone når emitZone kaldes med en arbejdszone', () => {
    const { getByText } = render(<CoworkZones>{(z) => <div>zone:{z}</div>}</CoworkZones>)
    act(() => emitZone('capacity'))
    expect(getByText('zone:capacity')).toBeInTheDocument()
  })

  it('husker en arbejdszone-navigation der sker før fladen monteres', () => {
    emitZone('workspace')
    const { getByText } = render(<CoworkZones>{(z) => <div>zone:{z}</div>}</CoworkZones>)
    expect(getByText('zone:workspace')).toBeInTheDocument()
  })

  it('lader arbejdszonen være urørt når emitZone kaldes med en indstillingszone', () => {
    const { getByText } = render(<CoworkZones>{(z) => <div>zone:{z}</div>}</CoworkZones>)
    act(() => emitZone('general'))
    expect(getByText('zone:mc')).toBeInTheDocument()
  })
})
