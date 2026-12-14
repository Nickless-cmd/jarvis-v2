/**
 * Dev-servere fra `<repo-rod>/.claude/launch.json` til browser-panelets tom-tilstand.
 *
 * Rendereren har ikke adgang til filsystemet (og `.claude/` ligger uden for `public/`),
 * så main-processen læser filen fra disk via IPC-kanalen `launch:laes` og eksponerer
 * den på `window.jarvisDesk.launch.laes()`. Uden Electron-bro (web/PWA) returneres `[]`.
 */

export interface LaunchServer {
  navn: string
  kommando: string
  port: number
  cwd?: string
}

interface LaunchBridge {
  laes?: () => Promise<LaunchServer[]>
}

function launchBridge(): LaunchBridge | undefined {
  if (typeof window === 'undefined') return undefined
  return (window as unknown as { jarvisDesk?: { launch?: LaunchBridge } }).jarvisDesk?.launch
}

export async function laesLaunchServers(): Promise<LaunchServer[]> {
  const bro = launchBridge()
  if (!bro || typeof bro.laes !== 'function') return []
  try {
    const list = await bro.laes()
    return Array.isArray(list) ? list : []
  } catch {
    return []
  }
}
