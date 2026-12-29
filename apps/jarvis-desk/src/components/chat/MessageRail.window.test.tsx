import { fireEvent, render, screen } from '@testing-library/react'
import { useRef } from 'react'
import { expect, it, vi } from 'vitest'
import { MessageRail, type RailAnchor } from './MessageRail'

function Window({ anchors, ids }: { anchors: RailAnchor[]; ids: string[] }) {
  const ref = useRef<HTMLDivElement>(null)
  return <>
    <MessageRail containerRef={ref} anchors={anchors} onTogglePin={vi.fn()} />
    <div ref={ref}>{ids.map(id => <div data-rail-id={id} key={id}
      ref={el => { if (el) el.getBoundingClientRect = () => new DOMRect(0, 180, 90, 50) }} />)}</div>
  </>
}

const chapters = ['a', 'b', 'c'].map(id => ({ id, label: id }))
function open() {
  fireEvent.click(screen.getByRole('button', { name: 'Find i samtalen' }))
  return document.querySelectorAll('.saved-item [aria-current=true]')
}

it('finder sidste kapitel før det monterede udsnit, selv uden monterede ankre', () => {
  render(<Window anchors={chapters} ids={['d', 'e']} />)
  expect(open()[0]).toHaveTextContent('c')
})

it('bruger forrige kapitel før næste kapitel rammer toppen, selv med delt markør', () => {
  render(<Window anchors={[...chapters.slice(0, 2), { id: 'c', label: 'Skel', slags: 'komprimering' }, chapters[2]!]} ids={['x', 'c']} />)
  expect(open()[0]).toHaveTextContent('b')
})

it('prioriterer et gemt punkt ved samme mål som en komprimering', () => {
  render(<Window anchors={[{ id: 'c', label: 'Skel', slags: 'komprimering' }, { ...chapters[2]!, slags: 'fastgjort' }]} ids={['c']} />)
  const rows = open()
  expect(rows).toHaveLength(1)
  expect(rows[0]).toHaveTextContent('c')
})

it('viser et enkelt bogmærke uden serverkapitler', () => {
  render(<Window anchors={[{ ...chapters[0]!, slags: 'fastgjort' }]} ids={['a']} />)
  expect(open()[0]).toHaveTextContent('a')
  expect(screen.getByText('I samtalen · 1 sted')).toBeInTheDocument()
})

function udvid() {
  const containerRef = { current: document.createElement('div') }
  const sektion = containerRef.current
  const tilføj = (id: string) => {
    const row = document.createElement('div')
    row.dataset.railId = id
    row.scrollIntoView = vi.fn()
    sektion.append(row)
    return row
  }
  const ny = tilføj('c')
  const { unmount } = render(<MessageRail containerRef={containerRef} anchors={chapters}
    sikrRendering={() => true} onTogglePin={vi.fn()} />)
  const klik = (label: string) => {
    open()
    fireEvent.click(screen.getByText(label))
  }
  klik('a')
  return { tilføj, ny, klik, unmount }
}

it('venter på den ældre række og hopper én gang, også ved senere montering', async () => {
  const { tilføj } = udvid()
  tilføj('b')
  await Promise.resolve()
  const a = tilføj('a')
  await Promise.resolve()
  expect(a.scrollIntoView).toHaveBeenCalledOnce()
  tilføj('d')
  await Promise.resolve()
  expect(a.scrollIntoView).toHaveBeenCalledOnce()
})

it.each(['rul', 'nyt spring', 'sessionsskift'])('aflyser et ventende spring ved %s', async afbryd => {
  const { tilføj, ny, klik, unmount } = udvid()
  if (afbryd === 'rul') fireEvent.wheel(document)
  if (afbryd === 'nyt spring') klik('c')
  if (afbryd === 'sessionsskift') unmount()
  const a = tilføj('a')
  await Promise.resolve()
  expect(a.scrollIntoView).not.toHaveBeenCalled()
  expect(ny.scrollIntoView).toHaveBeenCalledTimes(afbryd === 'nyt spring' ? 1 : 0)
})
