import { it, expect } from 'vitest'
import userEvent from '@testing-library/user-event'
import { render, screen, fireEvent } from '@testing-library/react'
import { NativeChart } from './NativeChart'
import { parseChart } from './nativeChartModel'
it('splits null gaps and provides exact accessible table and local series controls', () => {
  const spec = parseChart({ title: 'Usage', series: [{ name: 'A', values: [2, null, 6] }, { name: 'B', values: [1, 2, 3] }], xLabels: ['Mon', 'Tue', 'Wed'], yAxis: { unit: 'GB' } })!
  const { container } = render(<NativeChart spec={spec} />)
  expect(container.querySelectorAll('polyline')).toHaveLength(3)
  expect(screen.getByRole('table')).toHaveTextContent('TueIngen data2 GB')
  fireEvent.click(screen.getByRole('button', { name: 'A' }))
  expect(screen.getByRole('button', { name: 'A' })).toHaveAttribute('aria-pressed', 'false')
  expect(container.querySelectorAll('circle')).toHaveLength(3)
  expect(screen.getByRole('table')).toHaveTextContent('6 GB')
})
it('provides bounded range zoom and point details through native keyboard controls', () => {
  render(<NativeChart spec={parseChart({ kind: 'scatter', series: [{ name: 'S', values: [1, 2, 3, 4] }] })!} />)
  fireEvent.change(screen.getByLabelText('Fra punkt'), { target: { value: '2' } })
  expect(screen.getByLabelText('Fra punkt')).toHaveValue('2')
  fireEvent.change(screen.getByLabelText('Punktdetaljer'), { target: { value: '3' } })
  expect(screen.getByRole('status')).toHaveTextContent('S: 4')
  fireEvent.click(screen.getByRole('button', { name: 'Nulstil zoom' }))
  expect(screen.getByLabelText('Fra punkt')).toHaveValue('0')
})
it('renders negative bars below zero and positive bars above zero', () => {
  const { container } = render(<NativeChart spec={parseChart({ kind: 'bar', series: [{ values: [-4, 6, 0] }] })!} />)
  const bars = container.querySelectorAll('rect.native-chart-soejle')
  expect(bars[0]).toHaveAttribute('y', '96')
  expect(bars[0]).toHaveAttribute('height', '56')
  expect(bars[1]).toHaveAttribute('y', '12')
  expect(bars[1]).toHaveAttribute('height', '84')
  expect(bars[2]).toHaveAttribute('height', '0')
})
it('preserves local series selection on compatible prop revision', () => {
  const spec = parseChart({ series: [{ name: 'Stable', values: [1, 2] }] })!
  const { rerender } = render(<NativeChart spec={spec} />)
  fireEvent.click(screen.getByRole('button', { name: 'Stable' }))
  rerender(<NativeChart spec={{ ...spec, title: 'Revised', series: [{ name: 'Stable', values: [3, 4] }] }} />)
  expect(screen.getByRole('button', { name: 'Stable' })).toHaveAttribute('aria-pressed', 'false')
  expect(screen.getByRole('table')).toHaveTextContent('4')
})

it('toggles a series with keyboard and retains focus', async () => {
  const user = userEvent.setup()
  render(<NativeChart spec={parseChart({ series: [{ name: 'Keys', values: [1, 2] }] })!} />)
  const button = screen.getByRole('button', { name: 'Keys' })
  button.focus()
  await user.keyboard('{Enter}')
  expect(button).toHaveAttribute('aria-pressed', 'false')
  expect(button).toHaveFocus()
  await user.keyboard(' ')
  expect(button).toHaveAttribute('aria-pressed', 'true')
})
it('keeps endpoint numeric and date bars inside the plot', () => {
  for (const xAxis of [{type:'number' as const,values:[0,100]}, {type:'date' as const,values:['2026-01-01','2026-02-01']}]) {
    const spec=parseChart({kind:'bar',series:[{name:'Count',values:[1,2]}],xAxis})!
    const {container,unmount}=render(<NativeChart spec={spec}/>)
    for (const bar of container.querySelectorAll('rect.native-chart-soejle')) {
      const x=Number(bar.getAttribute('x')), width=Number(bar.getAttribute('width'))
      expect(x).toBeGreaterThanOrEqual(40)
      expect(x+width).toBeLessThanOrEqual(350)
    }
    unmount()
  }
})
