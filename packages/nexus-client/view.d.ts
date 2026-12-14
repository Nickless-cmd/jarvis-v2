import type { NexusReadClient } from './client.js';
export function mountNexusWorkspace(
  root: HTMLElement,
  options: { client: NexusReadClient; identity: { principal: string; mandate_revision?: string; capabilities?: string[] }; onDisconnect: (reason?: string) => void; disconnectLabel?: string },
): () => void;
