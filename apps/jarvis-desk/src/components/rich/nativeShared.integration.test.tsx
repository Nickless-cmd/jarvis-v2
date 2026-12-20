import { readFileSync } from 'node:fs'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { FladeApiContext, FladePraesentationContext, NativeRichBlock, parseNativeRichSpec } from './NativeRichBlock'
import { WidgetPrompt } from './WidgetBlock'
const fixture = () => JSON.parse(readFileSync('../../docs/analysis/iu2-s1s4/capacity-shared.json','utf8'))
it('production composition updates existing scene/stats/chart locally and retains compatible revision values', () => {
  const send = vi.fn(), fetcher = vi.spyOn(globalThis,'fetch')
  const raw = fixture()
  const view = render(<WidgetPrompt.Provider value={send}><NativeRichBlock code={JSON.stringify(raw)} /></WidgetPrompt.Provider>)
  fireEvent.change(screen.getByRole('slider',{name:/Hypothetical RAM capacity/}),{target:{value:'64'}})
  expect(within(screen.getByRole('region',{name:'Synthetic fixture values, not live measurements'})).getByText('40')).toBeInTheDocument()
  expect(view.container.querySelector('.native-scene-flade rect')).toHaveAttribute('width','62.5')
  raw.title = 'Compatible updated explanation'
  view.rerender(<WidgetPrompt.Provider value={send}><NativeRichBlock code={JSON.stringify(raw)} /></WidgetPrompt.Provider>)
  expect(screen.getByRole('slider',{name:/Hypothetical RAM capacity/})).toHaveValue('64')
  expect(within(screen.getByRole('region',{name:'Synthetic fixture values, not live measurements'})).getByText('40')).toBeInTheDocument()
  expect(send).not.toHaveBeenCalled(); expect(fetcher).not.toHaveBeenCalled()
  fetcher.mockRestore()
})
it('production parser fails closed on malformed shared composition', () => {
  const raw = fixture(); raw.shared.derived[0].expr = 'unknown + 1'
  expect(parseNativeRichSpec(JSON.stringify(raw))).toBeNull()
})

it('rejects shared input before legacy slider normalization can clamp it', () => {
  const raw = fixture(); raw.children[0].fields[0].value = 999
  expect(parseNativeRichSpec(JSON.stringify(raw))).toBeNull()
})
it('bound slider changes never enter the existing server snapshot path', () => {
  vi.useFakeTimers()
  const fetcher = vi.spyOn(globalThis,'fetch').mockRejectedValue(new Error('unexpected network'))
  render(<FladeApiContext.Provider value={{apiBaseUrl:'http://offline.invalid',authToken:'test'}}>
    <FladePraesentationContext.Provider value={{sessionId:'s',beskedId:'m',instans:'b'}}>
      <NativeRichBlock code={JSON.stringify(fixture())} />
    </FladePraesentationContext.Provider>
  </FladeApiContext.Provider>)
  fireEvent.change(screen.getByRole('slider',{name:/Hypothetical RAM capacity/}),{target:{value:'64'}})
  vi.advanceTimersByTime(1000)
  expect(fetcher).not.toHaveBeenCalled()
  fetcher.mockRestore(); vi.useRealTimers()
})
