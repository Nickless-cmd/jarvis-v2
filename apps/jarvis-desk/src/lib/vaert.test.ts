import { afterEach, describe, expect, it, vi } from 'vitest'
import { erDesk, gemEnhedsnavn, hentKlientVaert, laesEnhedsnavn } from './vaert'

describe('vaert', () => {
  afterEach(() => { delete (window as any).jarvisDesk; localStorage.clear(); vi.restoreAllMocks() })
  it('prefers a trimmed user name and deletes empty names', async () => {
    gemEnhedsnavn('  Min PC '); expect(laesEnhedsnavn()).toBe('Min PC'); expect(await hentKlientVaert()).toBe('Min PC')
    gemEnhedsnavn(' '); expect(laesEnhedsnavn()).toBe('')
  })
  it('uses Electron hostname and falls back on empty or rejected responses', async () => {
    const hostname = vi.fn().mockResolvedValueOnce(' host ').mockResolvedValueOnce(' ').mockRejectedValueOnce(new Error('x'))
    ;(window as any).jarvisDesk = { vaert: { hostname } }; expect(erDesk()).toBe(true)
    expect(await hentKlientVaert()).toBe('host'); expect(await hentKlientVaert('fallback')).toBe('fallback'); expect(await hentKlientVaert('fallback')).toBe('fallback')
  })
  it('uses the PWA fallback without a bridge', async () => expect(await hentKlientVaert()).toBe('Denne enhed'))
})
