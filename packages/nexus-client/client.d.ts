export class NexusReadClient {
  constructor(options: { baseUrl: string; token: string; external?: boolean; fetchImpl?: typeof fetch });
  endpoint: string;
  connect(): Promise<{ principal: string; mandate_revision?: string; capabilities?: string[] }>;
  verifyIdentity(): Promise<{ principal: string; mandate_revision?: string; capabilities?: string[] }>;
  read(operation: string, params?: Record<string, unknown>): Promise<Record<string, unknown>>;
  close(): Promise<void>;
}
