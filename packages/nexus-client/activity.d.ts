import type { NexusReadClient } from './client.js';
export function watchInboxChanges(client: Pick<NexusReadClient, 'read'>, callbacks: {
  onChanges: (change: { initial: boolean; count: number; resyncRequired: boolean }) => void;
  onStatus: (message: string) => void;
  isPaused?: () => boolean;
}): () => void;
