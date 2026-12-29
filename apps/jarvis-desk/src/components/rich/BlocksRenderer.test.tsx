import { describe, it, expect, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { BlocksRenderer } from './BlocksRenderer'
import type { ContentBlock } from '../../lib/sseProtocol'
import { SettingsProvider } from '../../contexts/SettingsContext'

function renderBlocks(blocks: ContentBlock[], streaming = false) {
  return render(<SettingsProvider><BlocksRenderer blocks={blocks} density="compact" streaming={streaming} /></SettingsProvider>)
}

describe('BlocksRenderer progress', () => {
  it('viser en ærlig billed-animation mens generatoren kører', () => {
    renderBlocks([{ type: 'tool_use', id: 'im1', name: 'openrouter_image', input: { prompt: 'kat' }, status: 'running' }], true)
    expect(screen.getByLabelText('Genererer billede')).toBeInTheDocument()
    expect(screen.queryByText(/\d+%/)).not.toBeInTheDocument()
  })

  it('samler genererede varianter i ét galleri', () => {
    renderBlocks([
      { type: 'image', src: 'data:image/png;base64,AAAA', filename: 'a.png', kilde: 'generated', tool_use_id: 'im1' },
      { type: 'image', src: 'data:image/png;base64,BBBB', filename: 'b.png', kilde: 'generated', tool_use_id: 'im1' },
    ])
    expect(screen.getByTestId('generated-image-gallery')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Vælg b.png' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Vælg b.png' }))
    expect(screen.getByRole('button', { name: 'Åbn b.png i fuld størrelse' })).toBeInTheDocument()
  })
  // MessageRow viser «Redigerede N filer» efter det færdige svar; denne
  // blok-renderer viser kun selve beskedens indhold.
  it('viser IKKE længere et Forløb-spor under streaming', () => {
    const blocks: ContentBlock[] = [
      { type: 'text', text: 'Færdig.' },
      { type: 'tool_use', id: 'c1', name: 'read_file', input: { path: 'x.py' }, status: 'done' },
      { type: 'progress', tool_use_id: 'c1', parent_tool_use_id: null, message: 'Læste fil: x.py', status: 'done' },
    ]
    renderBlocks(blocks, true)
    expect(screen.queryByText(/Forløb/)).not.toBeInTheDocument()
    expect(screen.queryByText('Læste fil: x.py')).not.toBeInTheDocument()
  })

  it('en LÆST fil er ikke en redigeret fil — intet kort', () => {
    renderBlocks([
      { type: 'tool_use', id: 'c1', name: 'read_file', input: { path: 'x.py' }, status: 'done' },
    ], true)
    expect(screen.queryByText(/Redigerede/)).not.toBeInTheDocument()
  })

  it('kortet ejes af MessageRow og duplikeres ikke i blok-rendereren', () => {
    renderBlocks([
      { type: 'tool_use', id: 'c1', name: 'write_file', input: { path: 'src/x.py' }, status: 'done' },
    ], false)
    expect(screen.queryByText('Redigerede 1 fil')).not.toBeInTheDocument()
  })

  it('lader tekst-only besked være uændret (intet kort)', () => {
    renderBlocks([{ type: 'text', text: 'bare tekst' }])
    expect(screen.getByText('bare tekst')).toBeInTheDocument()
    expect(screen.queryByText(/Redigerede/)).not.toBeInTheDocument()
  })

  it('viser INTET spor når turen er slut — så der kun er ét forløb', () => {
    renderBlocks([
      { type: 'progress', tool_use_id: 'c1', parent_tool_use_id: null, message: 'Trin 1', status: 'done' },
    ], false)
    expect(screen.queryByText(/Forløb/)).not.toBeInTheDocument()
    expect(screen.queryByText('Trin 1')).not.toBeInTheDocument()
  })

  it('lader tool-only besked være uændret (ingen Forløb)', () => {
    renderBlocks([
      { type: 'tool_use', id: 'c1', name: 'bash', input: {}, status: 'done' },
    ])
    expect(screen.queryByText(/Forløb/)).not.toBeInTheDocument()
  })
})

describe('Gentagne flader', () => {
  it('bevarer det andet kalds afspiller, når første kopi af samme video forsvinder', () => {
    const video = (id: string): ContentBlock => ({ type: 'video', src: 'data:video/mp4;base64,AAAA',
      filename: 'film.mp4', attachment_id: 'film-id', tool_use_id: id })
    const view = (ids: string[]) => <SettingsProvider><BlocksRenderer density="compact" streaming={false}
      blocks={ids.map(video)} /></SettingsProvider>
    const { container, rerender } = render(view(['a', 'b']))
    const players = container.querySelectorAll('video')
    expect(players).toHaveLength(2)
    rerender(view(['b']))
    expect(container.querySelector('video')).toBe(players[1])
  })

  it('holder gentagne referencer, gallerier, miniaturebilleder og tekstdelinger adskilt', () => {
    const image: ContentBlock = { type: 'image', src: 'data:image/png;base64,AAAA', filename: 'a.png',
      attachment_id: 'samme', kilde: 'generated', tool_use_id: 'a' }
    const file: ContentBlock = { type: 'file', filename: 'a.pdf', attachment_id: 'samme' }
    const text: ContentBlock = { type: 'text', text: 'Del', blokId: 'id' }
    const errors = vi.spyOn(console, 'error')
    try {
      renderBlocks([image, image, { ...image, tool_use_id: 'b' }, file, file, text, text, { ...text, blokId: 'id:part:1' }])
      expect(screen.getAllByTestId('generated-image-gallery')).toHaveLength(2)
      expect(errors.mock.calls.filter(([msg]) => String(msg).includes('same key'))).toEqual([])
    } finally {
      errors.mockRestore()
    }
  })
})
