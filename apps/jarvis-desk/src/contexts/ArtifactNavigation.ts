import { createContext } from 'react'
import type { MappeValg } from '../lib/artefakter'

export type CodeFile = MappeValg & { path: string; rel: string; origin: string }

export const ArtifactNavigation = createContext<{
  openOrigin: (id: string) => boolean
  openFile: (file: CodeFile) => void
  goToMessage?: (id: string) => void
} | null>(null)
