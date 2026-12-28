import { render, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { HELE_KATALOG } from '../../harness/fladeKatalog'
import { SettingsProvider } from '../../contexts/SettingsContext'
import { FladeKontrolContext, NativeRichBlock } from './NativeRichBlock'
import { playSurface, useSoftBlink } from './softBlink'

const cancel = vi.fn()
const animate = vi.fn((_frames: Keyframe[], _options: KeyframeAnimationOptions) => ({ cancel }))
const original = Element.prototype.animate
beforeEach(() => {
  Element.prototype.animate = animate as unknown as typeof original
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
})
afterEach(() => {
  Element.prototype.animate = original
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})
function Host({ id, live=true, children }: {id:string; live?:boolean; children?:React.ReactNode}) {
  const ref = useSoftBlink(id, live)
  return <div ref={ref}>{children}</div>
}

describe('soft blink at live release', () => {
  it('only once, no revision, replay, history, PiP or remount restart', async () => {
    const card = (key:string) => <div data-blink-ready="b" key={key}><div className="native-rich">{key}</div></div>
    const view = render(<Host id="release" />)
    view.rerender(<Host id="release">{card('a')}</Host>)
    await waitFor(() => expect(animate).toHaveBeenCalledOnce())
    view.rerender(<Host id="release">{card('b')}</Host>)
    await Promise.resolve()
    view.unmount()
    const again = render(<Host id="release" />)
    again.rerender(<Host id="release">{card('c')}</Host>)
    await Promise.resolve()
    again.rerender(<Host id="history" live={false}>{card('d')}</Host>)
    again.rerender(<Host id="replay">{card('e')}</Host>)
    await Promise.resolve()
    expect(animate).toHaveBeenCalledOnce()
    expect(cancel).toHaveBeenCalled()
  })

  it('handles incomplete, multiple and interrupted surfaces without changing the DOM', async () => {
    const view = render(<Host id="two"><div className="flade-pending" /></Host>)
    expect(animate).not.toHaveBeenCalled()
    view.rerender(<Host id="two"><div data-blink-ready="1">A</div><div data-blink-ready="2">B</div></Host>)
    await waitFor(() => expect(animate).toHaveBeenCalledTimes(2))
    document.dispatchEvent(new Event('visibilitychange'))
    expect(cancel).toHaveBeenCalledTimes(2)
    expect(view.container.textContent).toBe('AB')
  })

  it('only starts a diagram when the pending wrapper gets its actual diagram', async () => {
    const view = render(<Host id="diagram"><div className="mermaid-block mermaid-pending">...</div></Host>)
    expect(animate).not.toHaveBeenCalled()
    view.rerender(<Host id="diagram"><div className="mermaid-block"><svg /></div></Host>)
    await waitFor(() => expect(animate).toHaveBeenCalledOnce())
  })

  it('respects reduced motion and treats a new iframe as an opaque surface', async () => {
    vi.stubGlobal('matchMedia', () => ({ matches: true }))
    const view = render(<Host id="reduce" />)
    view.rerender(<Host id="reduce"><div className="rv-widget"><iframe /></div></Host>)
    await Promise.resolve()
    expect(animate).not.toHaveBeenCalled()
  })

  it('matches timing, uses no slide, and bounds a large table', () => {
    const root = document.createElement('div')
    root.setAttribute('data-blink-ready','box')
    root.innerHTML = '<div class="native-rich"><h4 class="native-rich-title">A</h4><dl class="native-stats"><div>B</div><div>C</div></dl><div class="native-progress-bjaelke"><span></span></div></div>'
    playSurface(root)
    expect(animate.mock.calls.map(([, o]) => [o.duration,o.delay])).toEqual([[310,0],[285,170],[285,258],[310,346]])
    expect(animate.mock.calls.every(([, options]) => options.id === 'jarvis-soft-blink')).toBe(true)
    const frames = animate.mock.calls[0]![0]
    expect(frames.map(f => [f.offset,f.opacity,f.filter])).toEqual([[0,0,'blur(2.6px)'],[.42,.66,'blur(.7px)'],[1,1,'blur(0px)']])
    expect(frames[0]!.transform).toBeUndefined()
    expect(animate.mock.calls[3]![0][0]!.transform).toBe('scaleX(0)')
    root.innerHTML = '<table><tbody>' + '<tr><td>R</td></tr>'.repeat(200) + '</tbody></table>'
    expect(playSurface(root)).toHaveLength(1)
  })
  it.each(['rv-widget','attachment-image','fil-raekke','generated-gallery','video-block','mermaid-block','flade-utilgaengelig'])('handles %s', async cls => {
    const view = render(<Host id={cls} />)
    view.rerender(<Host id={cls}><div className={cls}/></Host>)
    await waitFor(() => expect(animate).toHaveBeenCalledOnce())
  })
  it.each(Object.entries(HELE_KATALOG))('covers valid %s through its actual renderer', (kind,spec) => {
    const view = render(<SettingsProvider><FladeKontrolContext.Provider value>
      <NativeRichBlock code={JSON.stringify(spec)} fladeInstans={kind}/>
    </FladeKontrolContext.Provider></SettingsProvider>)
    const surface = view.container.querySelector<HTMLElement>('[data-blink-ready]')
    expect(surface).toBeTruthy()
    expect(playSurface(surface!).length).toBeGreaterThan(0)
  })
})

it('indexes a late gallery by source, not its changing display position', async () => {
  const img = (id: string) => <div key={id} className="generated-gallery" data-blink-source={id} />
  const view = render(<Host id="png-reorder" />)
  view.rerender(<Host id="png-reorder">{img('b')}</Host>)
  await waitFor(() => expect(animate).toHaveBeenCalledOnce())
  view.rerender(<Host id="png-reorder">{img('a')}{img('b')}</Host>)
  await waitFor(() => expect(animate).toHaveBeenCalledTimes(2))
  expect(animate.mock.contexts.map(el => (el as unknown as HTMLElement).dataset.blinkSource)).toEqual(['b', 'a'])
})

it('waits for the fetched image before playing a single blink', async () => {
  const view = render(<Host id="late-image" />)
  view.rerender(<Host id="late-image"><div className="generated-gallery">
    <span data-image-loading="true" />
  </div></Host>)
  await Promise.resolve()
  expect(animate).not.toHaveBeenCalled()
  view.rerender(<Host id="late-image"><div className="generated-gallery">
    <img className="generated-main" alt="" src="late.png" />
  </div></Host>)
  const image = view.container.querySelector('img')!
  Object.defineProperty(image, 'complete', { value: false, configurable: true })
  await Promise.resolve()
  expect(animate).not.toHaveBeenCalled()
  Object.defineProperty(image, 'complete', { value: true })
  image.dispatchEvent(new Event('load'))
  image.dispatchEvent(new Event('load'))
  await waitFor(() => expect(animate).toHaveBeenCalledOnce())
})
