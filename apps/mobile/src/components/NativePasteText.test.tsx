import { act, fireEvent, render, waitFor } from '@testing-library/react-native'
import { NativePasteText } from './NativePasteText'
import { nativePasteStore } from '../lib/nativePasteDisk'
import { getNativePaste } from '../lib/nativePasteApi'
jest.mock('../lib/nativePasteDisk', () => ({ nativePasteStore: jest.fn() }))
jest.mock('../lib/nativePasteApi', () => ({ getNativePaste: jest.fn() }))
const config = { apiBaseUrl: 'https://example.test/', authToken: 'fixture-a', localUserId: 'a' } // noqa: literal-credential — isolated fake test identity
it('expands locally without GET and clears private text on account change', async () => {
  jest.mocked(nativePasteStore).mockResolvedValue({ resolve: async () => 'private local text' } as any)
  const screen = await render(<NativePasteText text="[paste:abc +2 linjer]" config={config} style={{}} />)
  await act(async () => { fireEvent.press(screen.getByLabelText('Indsat tekst, 2 linjer')) })
  await waitFor(() => expect(screen.getByText('private local text')).toBeTruthy())
  expect(getNativePaste).not.toHaveBeenCalled()
  await screen.rerender(<NativePasteText text="[paste:abc +2 linjer]" config={{ ...config, authToken: 'fixture-b', localUserId: 'b' }} style={{}} />) // noqa: literal-credential — isolated fake test identity
  expect(screen.queryByText('private local text')).toBeNull()
})
it('reads historical references using authenticated GET for a legacy login', async () => {
  jest.mocked(getNativePaste).mockResolvedValue('historical text')
  const screen = await render(<NativePasteText text="[paste:old +1 linjer]" config={{ ...config, localUserId: undefined }} style={{}} />)
  await act(async () => { fireEvent.press(screen.getByLabelText('Indsat tekst, 1 linjer')) })
  expect(getNativePaste).toHaveBeenCalledWith(expect.objectContaining({ authToken: 'fixture-a' }), 'old') // noqa: literal-credential — isolated fake test identity
  expect(screen.getByText('historical text')).toBeTruthy()
})
