import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { AttachmentBlock } from './AttachmentBlock'
import { GeneratedImageGallery } from './ImageGeneration'

vi.mock('../../hooks/useSettings', () => ({ useSettings: () => ({ settings: null }) }))

const png = {
  type: 'image' as const, filename: 'diagram-20261228T120000-a9004cf1.png',
  src: 'data:image/png;base64,AAA', attachment_id: 'sample', mime_type: 'image/png',
}

it('bevarer diagrammets bredde ved skift fra live til reference og åbner originalen', () => {
  const view = render(<AttachmentBlock block={png} />)
  const button = screen.getByRole('button')
  expect(button).toHaveClass('diagram-png')
  view.rerender(<AttachmentBlock block={{ ...png, src: undefined }} />)
  expect(screen.getByRole('button')).toBe(button)
  fireEvent.click(button)
  const image = screen.getByRole('region', { name: 'Diagram i fuld størrelse' }).querySelector('img')
  expect(image).toHaveAttribute('src', png.src)
  fireEvent.keyDown(window, { key: 'Escape' })
  expect(screen.queryByRole('dialog')).toBeNull()
})

it('lader miniaturevalget skifte mellem diagram og almindeligt billede', () => {
  const photo = { ...png, filename: 'foto.png', attachment_id: 'photo' }
  const { container } = render(<GeneratedImageGallery images={[png, photo]} />)
  expect(container.querySelector('.diagram-png .generated-main')).toBeTruthy()
  expect(container.querySelector('.diagram-png .generated-thumbnail')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Vælg foto.png' }))
  expect(container.querySelector('.diagram-png')).toBeNull()
  expect(screen.queryByRole('dialog')).toBeNull()
})

it.each([
  { filename: 'diagram-ferie.png' },
  { filename: undefined, alt: png.filename },
  { mime_type: 'image/jpeg' },
])('bevarer almindeligt preview for %o', (over) => {
  render(<AttachmentBlock block={{ ...png, ...over }} />)
  expect(screen.getByRole('button')).not.toHaveClass('diagram-png')
})
