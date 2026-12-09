import type { NexusReadClient } from './client.js';
export function mountNexusWorkspace(
  root: HTMLElement,
  options: { client: NexusReadClient; identity: { principal: string }; onDisconnect: () => void; disconnectLabel?: string },
): () => void;
