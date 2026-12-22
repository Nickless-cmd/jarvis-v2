import { render } from '@testing-library/react'
import { expect, it } from 'vitest'
import { HtmlFlade } from './NativeHtmlFlade'

it('renders the server-packed document in a sandboxed srcdoc iframe without allow-same-origin', () => {
  const html = '<!doctype html><html><body><p>hello</p></body></html>'
  const { container } = render(<HtmlFlade spec={{ title: 'Rapport', html }} />)
  const frame = container.querySelector('iframe')
  expect(frame).not.toBeNull()
  expect(frame!.getAttribute('sandbox')).toBe('allow-scripts')
  expect(frame!.getAttribute('sandbox')).not.toContain('allow-same-origin')
  expect(container.querySelector('script')).toBeNull()
  expect(container.textContent).toContain('Rapport')
})
