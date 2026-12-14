export function parseNexusLink(hash: string): { tab: string; operation: string; params: Record<string, unknown> } | null;
export function nexusLinkFor(operation: string, params: Record<string, unknown>): string | null;
