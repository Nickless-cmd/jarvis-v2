import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { HouseholdSenses, projectSenses } from './HouseholdSenses'

const owner = { role: 'owner', session: Symbol() } as const
const partner = { role: 'partner', session: Symbol() } as const
const sample = {
  count: 2,
  latest_minute: '2026-12-28T07:21:00+00:00',
  extra: 'privat felt',
}

afterEach(() => vi.unstubAllGlobals())

describe('Husstandens udsnit af Sansernes arkiv', () => {
  it.each([owner, partner])('viser kun udsnittets størrelse og seneste minut for $role', viewer => {
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    const summary = projectSenses(viewer, sample)
    expect(summary).toEqual({ session: viewer.session, count: 2, minute: Date.UTC(2026, 11, 28, 7, 21) })
    const { container } = render(<HouseholdSenses viewer={viewer} summary={summary} />)
    expect(screen.getByRole('heading', { name: 'Sansernes arkiv' })).toBeVisible()
    expect(screen.getByText('2 de seneste 30 dage')).toBeVisible()
    expect(container.querySelector('time')).toHaveAttribute('datetime', '2026-12-28T07:21:00.000Z')
    expect(container.innerHTML).not.toContain('privat')
    expect(container.querySelector('button, a, input, img, iframe, pre, code')).toBeNull()
    expect(fetch).not.toHaveBeenCalled()
  })

  it('skelner mellem tomt arkiv og afvist eller ugyldigt svar', () => {
    const summary = projectSenses(partner, { latest_minute: null, count: 0 })
    const view = render(<HouseholdSenses viewer={partner} summary={summary} />)
    expect(screen.getByText('Ingen registrerede synsindtryk.')).toBeVisible()
    view.rerender(<HouseholdSenses viewer={partner} summary={projectSenses(partner, { detail: 'privat fejl' })} />)
    expect(view.container).toBeEmptyDOMElement()
  })

  it.each(['member', 'guest', 'external_peer', 'other', undefined])('skjuler alt ved rolle %s', role => {
    const viewer = { ...owner, role } as unknown as typeof owner
    expect(projectSenses(viewer, sample)).toBeNull()
    const { container } = render(<HouseholdSenses viewer={viewer} summary={projectSenses(owner, sample)} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('fjerner oplysningerne ved logout, brugerskift eller ny session med samme rolle', () => {
    const summary = projectSenses(owner, sample)
    const view = render(<HouseholdSenses viewer={owner} summary={summary} />)
    expect(view.container.querySelector('time')).toBeVisible()
    for (const viewer of [null, partner, { ...owner, session: Symbol() }]) {
      view.rerender(<HouseholdSenses viewer={viewer} summary={summary} />)
      expect(view.container).toBeEmptyDOMElement()
    }
  })

  it.each([null, '2026-02-31T12:00:00+00:00', '2026-02-10T12:00:00Z privat tekst', 'privat tekst'])(
    'afviser ugyldigt tidspunkt %#', captured_at => {
      expect(projectSenses(owner, { latest_minute: captured_at, count: 1 })).toBeNull()
    },
  )

  it('afviser antal uden for kontrakten og læser aldrig de private felter', () => {
    const record = { ...sample, get description() { throw Error('privat') } }
    expect(projectSenses(owner, record)?.count).toBe(2)
    for (const count of [0, -1, 0.1, '1', NaN, Infinity]) {
      expect(projectSenses(owner, { ...sample, count })).toBeNull()
    }
    expect(projectSenses(owner, { items: [], count: 0 })).toBeNull()
    expect(projectSenses(owner, { count: 1, latest_minute: null })).toBeNull()
  })
})
