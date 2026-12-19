import type { ApiConfig } from '../../lib/api'
import type { McpAppDescriptor } from '../../lib/sseProtocol'

/** Den gamle bro kan ikke bevise, at iframe-dokumentet ikke er navigeret. */
export function McpAppBlock(_props: {
  block: { attachment_id?: string; filename?: string; mcp_app?: McpAppDescriptor }
  config?: ApiConfig
}) {
  return <div className="rv-kort rv-widget-fejl">MCP App er midlertidigt utilgængelig.</div>
}
