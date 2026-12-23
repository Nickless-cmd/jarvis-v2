import { describe, expect, it } from 'vitest'
import { erRestriktivFrameSrcCsp } from './widgetBridgeGate'

// Den CSP API'et faktisk sender på UI-dokumentet (apps/api/jarvis_api/ui_static.py):
// `frame-src blob: https://www.youtube-nocookie.com` — YouTube-embeddet kræver
// den kendte origin, og porten skal acceptere præcis den, ikke alt andet.
const API_CSP = 'frame-src blob: https://www.youtube-nocookie.com'

describe('erRestriktivFrameSrcCsp', () => {
  it('accepterer den CSP API-et sender', () => {
    expect(erRestriktivFrameSrcCsp(API_CSP)).toBe(true)
  })

  it('accepterer blob: og de strenge kilder', () => {
    expect(erRestriktivFrameSrcCsp('frame-src blob:')).toBe(true)
    expect(erRestriktivFrameSrcCsp("frame-src 'none'")).toBe(true)
    expect(erRestriktivFrameSrcCsp("frame-src 'self'")).toBe(true)
  })

  it('afviser ukendte kilder (fail-closed)', () => {
    expect(erRestriktivFrameSrcCsp('frame-src https://evil.example')).toBe(false)
    expect(erRestriktivFrameSrcCsp('frame-src https://www.youtube.com')).toBe(false)
    expect(erRestriktivFrameSrcCsp('frame-src *')).toBe(false)
    expect(erRestriktivFrameSrcCsp('frame-src https:')).toBe(false)
  })

  it('afviser når frame-src mangler eller er tom', () => {
    expect(erRestriktivFrameSrcCsp('')).toBe(false)
    expect(erRestriktivFrameSrcCsp("default-src 'none'")).toBe(false)
    expect(erRestriktivFrameSrcCsp('frame-src')).toBe(false)
  })
})
