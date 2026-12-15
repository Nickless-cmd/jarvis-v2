import { render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { WidgetBlock } from './WidgetBlock'
const fetchSpy = vi.hoisted(() => vi.fn())
vi.mock('../../lib/api', () => ({ fetchBlobWithAuth: fetchSpy }))
it('shows a safe unavailable state without fetching or mounting widget HTML', () => {
  render(<WidgetBlock block={{ attachment_id: 'a1' }} config={{ apiBaseUrl: 'https://api.test' } as never} />)
  expect(screen.getByRole('status')).toBeTruthy()
  expect(document.querySelector('iframe')).toBeNull()
  expect(fetchSpy).not.toHaveBeenCalled()
})
