import { render } from '@testing-library/react-native'
import { MessageAttachments } from './MessageAttachments'

jest.mock('../state/AuthContext', () => ({ useAuth: () => ({ config: { apiBaseUrl: 'https://api.example/', authToken: 'token' } }) }))
jest.mock('./WidgetVedhaeftning', () => {
  const { Text } = require('react-native')
  return { erWidget: () => true, WidgetVedhaeftning: () => <Text>WIDGET RENDERED</Text> }
})

test.each([
  { mime_type: 'text/html;profile=mcp-app' },
  { mime_type: 'text/html', mcp_app: { server: 's', arguments: { sentinel: 'secret' } } },
])('viser ingen MCP-widget eller dokumentdata', async (fields) => {
  const view = await render(<MessageAttachments items={[{ type: 'file', attachment_id: 'a', kilde: 'generated', ...fields } as never]} />)
  expect(view.getByText('MCP App er midlertidigt utilgængelig.')).toBeTruthy()
  expect(view.queryByText('WIDGET RENDERED')).toBeNull()
  expect(view.queryByText('secret')).toBeNull()
})
