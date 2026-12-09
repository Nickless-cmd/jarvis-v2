export class NexusReadClient {
  constructor(options: { baseUrl: string; token: string; external?: boolean; fetchImpl?: typeof fetch });
  endpoint: string;
  connect(): Promise<{ principal: string }>;
  read(operation: string, params?: Record<string, unknown>): Promise<Record<string, unknown>>;
  close(): void;
}
