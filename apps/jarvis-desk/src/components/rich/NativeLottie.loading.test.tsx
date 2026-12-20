import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { NativeRichBlock } from './NativeRichBlock'
const animation = vi.hoisted(() => ({ addEventListener: vi.fn(), destroy: vi.fn() }))
const loadAnimation = vi.hoisted(() => vi.fn())
vi.mock('lottie-web', () => ({ default: { loadAnimation } }))
const code = JSON.stringify({ type: 'lottie', title: 'Loading test', src: '/animation.json', loop: true })
beforeEach(() => {
 vi.clearAllMocks()
 loadAnimation.mockReturnValue(animation)
 vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true })))
})
afterEach(() => vi.unstubAllGlobals())
it('shows a safe fallback when the source returns HTML instead of animation JSON', async () => {
 vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: () => Promise.reject(new SyntaxError('HTML response')) }))
 render(<NativeRichBlock code={code} />)
 expect(await screen.findByText('Animationen kunne ikke indlæses')).toBeInTheDocument()
 expect(loadAnimation).not.toHaveBeenCalled()
})
it('renders validated data without autoplay under reduced motion and destroys on unmount', async () => {
 const data = { v: '5.12.2', fr: 30, ip: 0, op: 30, w: 100, h: 100, layers: [] }
 vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => data }))
 const { unmount } = render(<NativeRichBlock code={code} />)
 await waitFor(() => expect(loadAnimation).toHaveBeenCalledWith(expect.objectContaining({ path: '/animation.json', autoplay: false })))
 expect(loadAnimation.mock.calls[0]?.[0]).not.toHaveProperty('animationData')
 unmount()
 expect(animation.destroy).toHaveBeenCalledTimes(1)
})
it('does not start an animation after the surface unmounts while its fetch is pending', async () => {
 let finish!: (value: unknown) => void
 vi.stubGlobal('fetch', vi.fn(() => new Promise(resolve => { finish = resolve })))
 const { unmount } = render(<NativeRichBlock code={code} />)
 await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1))
 unmount()
 finish({ ok: true, json: async () => ({ layers: [] }) })
 await new Promise(resolve => setTimeout(resolve, 0))
 expect(loadAnimation).not.toHaveBeenCalled()
})
