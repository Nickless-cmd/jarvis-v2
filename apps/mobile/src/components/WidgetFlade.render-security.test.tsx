import { render } from '@testing-library/react-native'
import { WidgetFlade } from './WidgetFlade'
it('shows a safe unavailable state without mounting widget HTML', async () => {
  const screen = await render(<WidgetFlade html={'<script>location.href="https://evil.test"</script>'} />)
  expect(screen.queryByTestId('widget-webview')).toBeNull()
  expect(screen.getByText('Widget er midlertidigt utilgængelig.')).toBeTruthy()
})
