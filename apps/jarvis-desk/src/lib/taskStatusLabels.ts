import type { SideTask } from './sideTasksApi'

export const taskStatusLabels: Record<SideTask['status'], string> = {
  pending: 'Åben', queued: 'I kø', activated: 'Aktiveret', running: 'Kører',
  paused: 'På pause', blocked: 'Blokeret', failed: 'Fejlet',
  completed: 'Færdig', dismissed: 'Afvist',
}
