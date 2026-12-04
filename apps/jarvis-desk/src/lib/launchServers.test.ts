import { afterEach, describe, expect, it, vi } from 'vitest'
import { laesLaunchServers, type LaunchServer } from './launchServers'

function sætLaunchBro(laes: () => Promise<LaunchServer[]>) {
  ;(window as unknown as { jarvisDesk?: unknown }).jarvisDesk = {
    launch: { laes },
  }
}

describe('laesLaunchServers', () => {
  afterEach(() => {
    delete (window as unknown as { jarvisDesk?: unknown }).jarvisDesk
    vi.restoreAllMocks()
  })

  it('returnerer servere fra Electron-broen når den findes', async () => {
    const forventet: LaunchServer[] = [
      { navn: 'ui', kommando: 'npm run dev', port: 5173, cwd: 'apps/jarvis-desk' },
      { navn: 'desk', kommando: 'npm run dev:desk', port: 5174, cwd: 'apps/jarvis-desk' },
    ]
    const laes = vi.fn(async () => forventet)
    sætLaunchBro(laes)

    const resultat = await laesLaunchServers()
    expect(laes).toHaveBeenCalledTimes(1)
    expect(resultat).toEqual(forventet)
  })

  it('returnerer tom liste når broen findes men filen gav []', async () => {
    const laes = vi.fn(async () => [])
    sætLaunchBro(laes)

    const resultat = await laesLaunchServers()
    expect(laes).toHaveBeenCalledTimes(1)
    expect(resultat).toEqual([])
  })

  it('returnerer tom liste uden Electron-bro (PWA/web)', async () => {
    delete (window as unknown as { jarvisDesk?: unknown }).jarvisDesk

    const resultat = await laesLaunchServers()
    expect(resultat).toEqual([])
  })

  it('returnerer tom liste hvis bro-kaldet fejler i stedet for at kaste', async () => {
    const laes = vi.fn(async () => { throw new Error('ipc fejl') })
    sætLaunchBro(laes)

    const resultat = await laesLaunchServers()
    expect(resultat).toEqual([])
  })
})
