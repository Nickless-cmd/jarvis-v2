import { accentByName, paletteFor } from './palettes'

// Komponenter uden en aktiv temakontekst bruger samme grundfarver som Companion.
export const tokens = {
  color: paletteFor('dark', accentByName('gron')),
  radius: {
    sm: 6,
    md: 10,
    lg: 16,
    xl: 20,
    pill: 999
  },
  spacing: {
    xs: 4,
    sm: 8,
    md: 12,
    lg: 16,
    xl: 24
  },
  // Animations-sandhed (ms). breath = liveness-åndedræt, heartbeat = notif-prik.
  motion: {
    durFast: 160,
    durBase: 250,
    breath: 3000,
    heartbeat: 1400
  }
} as const
