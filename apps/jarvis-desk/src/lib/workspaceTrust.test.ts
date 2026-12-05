import { describe, it, expect, vi, beforeEach } from 'vitest'
import { hentTrustedFolders } from './workspaceTrust'

const cfg = { apiBaseUrl: 'http://test', authToken: 't' }

beforeEach(() => {
  vi.restoreAllMocks()
})

/**
 * Regression (5/12-2026): menuen viste "[object Object]" i stedet for en sti.
 *
 * `GET /chat/workspace-trust/list` svarer med det `list_trusted` returnerer —
 * `[{kind, root, trusted_at}]` — ikke rene strenge. Fixturen her er den
 * faktiske form fra `core/services/workspace_trust.py:161`, ikke en
 * forenklet udgave, så testen fanger kontrakten og ikke bare min antagelse.
 */
function svar(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'content-type': 'application/json' },
  })
}

describe('hentTrustedFolders', () => {
  it('læser root ud af serverens objekt-rækker', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        svar({
          folders: [
            { kind: 'workstation', root: '/media/projects/jarvis-v2', trusted_at: '2026-12-05 20:00:00' },
            { kind: 'container', root: '/media/projects', trusted_at: '2026-12-04 10:00:00' },
          ],
        }),
      ),
    )

    const ud = await hentTrustedFolders(cfg, 'workstation')

    expect(ud).toEqual(['/media/projects/jarvis-v2', '/media/projects'])
    // Ingen række må blive en stringificeret objekt-repræsentation.
    expect(ud?.some((x) => x.includes('[object'))).toBe(false)
  })

  it('tåler stadig rene strenge, hvis ruten forenkles', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(svar({ folders: ['/a', '/b'] })))

    expect(await hentTrustedFolders(cfg, 'workstation')).toEqual(['/a', '/b'])
  })

  it('springer tomme og ukendte rækker over i stedet for at vise dem', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(svar({ folders: [{ root: '' }, {}, { root: '/ok' }, null] })),
    )

    expect(await hentTrustedFolders(cfg, 'workstation')).toEqual(['/ok'])
  })

  it('svarer null ved fejl, så fladen kan sige «kunne ikke hentes»', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 500 })))

    expect(await hentTrustedFolders(cfg, 'workstation')).toBeNull()
  })
})
