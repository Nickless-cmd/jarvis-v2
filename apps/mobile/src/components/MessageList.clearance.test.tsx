import { act, fireEvent, render } from '@testing-library/react-native'
import { FlatList, StyleSheet } from 'react-native'
import { MessageList } from './MessageList'

it('reserverer kun det målte overlap ved ventelinje og svar og lader læseren stå', async () => {
  jest.useFakeTimers()
  const scroll = jest.spyOn(FlatList.prototype, 'scrollToOffset').mockImplementation(() => undefined)
  try {
    const view = (inset: number, svar = false) => <MessageList
      messages={[{ id: 'm', role: 'user', content: 'Hej', created_at: '2026-12-27T00:00:00Z' }]}
      presentation="chat" working arbejdslinje="Arbejder" bottomInset={inset}
      finalAnswerStarted={svar} blocks={svar ? [{ type: 'text', text: 'Svar.' }] : []}
    />
    const screen = await render(view(168))
    const tråd = () => screen.getByTestId('traad')
    const bund = () => StyleSheet.flatten(tråd().props.contentContainerStyle).paddingTop
    expect(bund()).toBe(168)
    expect(screen.getByText('Arbejder')).toBeTruthy()
    await fireEvent(tråd(), 'contentSizeChange', 400, 900)
    await fireEvent(tråd(), 'scrollBeginDrag')
    scroll.mockClear()
    await act(async () => { screen.rerender(view(478, true)) })
    await fireEvent(tråd(), 'contentSizeChange', 400, 1210)
    expect(bund()).toBe(478)
    await act(async () => { screen.rerender(view(92, true)) })
    expect(bund()).toBe(92)
    expect(scroll).not.toHaveBeenCalled()
    await screen.unmount()
  } finally {
    scroll.mockRestore()
    jest.useRealTimers()
  }
})
