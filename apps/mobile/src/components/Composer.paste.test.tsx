import { act, fireEvent, render, waitFor } from '@testing-library/react-native'
import { createHash } from 'node:crypto'
import { Composer } from './Composer'
import { NativePasteStore } from '../lib/nativePasteStore'
import { nativePasteStore } from '../lib/nativePasteDisk'
import { postNativePaste } from '../lib/nativePasteApi'
jest.mock('../lib/nativePasteDisk', () => ({ nativePasteStore: jest.fn() }))
jest.mock('../lib/nativePasteApi', () => ({ postNativePaste: jest.fn() }))
jest.mock('../lib/forslag', () => ({ INTET_FORSLAG: { tekst: '' }, HENT_PAUSE_MS: 100000, hentNaesteForslag: jest.fn(async () => ({ tekst: '' })), meldValg: jest.fn() }))
const config = { apiBaseUrl: 'https://example.test/', authToken: 'fixture', localUserId: 'owner-a' } // noqa: literal-credential — isolated fake test identity
const body = 'æøå 🚀\n'.repeat(25)
let persisted: string | null, store: NativePasteStore
beforeEach(() => {
  persisted = null
  store = new NativePasteStore('owner-a', { read: async () => persisted, write: async value => { persisted = value }, clear: async () => { persisted = null }, hash: async text => createHash('sha256').update(text).digest('hex') })
  jest.mocked(nativePasteStore).mockResolvedValue(store)
  jest.mocked(postNativePaste).mockReset().mockResolvedValue({ paste_id: 'canonical', reference: '[paste:canonical +25 linjer]' })
})
async function open(screen: Awaited<ReturnType<typeof render>>) {
  await act(async () => { if (screen.queryByTestId('composer-rest')) fireEvent.press(screen.getByTestId('composer-rest')) })
  await waitFor(() => expect(screen.getByTestId('composer-input')).toBeTruthy())
}
it('persists a middle insertion, restores after remount, sends canonical content in the original order', async () => {
  const onSend = jest.fn(async () => {})
  let screen = await render(<Composer config={config} sessionId="one" onSend={onSend} onStop={jest.fn()} />)
  await open(screen)
  await act(async () => { fireEvent.changeText(screen.getByTestId('composer-input'), 'before after') })
  await act(async () => { fireEvent.changeText(screen.getByTestId('composer-input'), 'before ' + body + 'after') })
  await waitFor(() => expect(screen.getByText('Indsat tekst · 25 linjer · gemt krypteret')).toBeTruthy())
  expect(postNativePaste).not.toHaveBeenCalled()
  expect(screen.getByTestId('composer-input').props.value).not.toContain(body)
  await screen.unmount()
  screen = await render(<Composer config={config} sessionId="one" onSend={onSend} onStop={jest.fn()} />)
  await waitFor(() => expect(screen.getByTestId('composer-input').props.value).toContain('[Indsat '))
  await act(async () => { fireEvent.press(screen.getByTestId('composer-button')) })
  await waitFor(() => expect(onSend).toHaveBeenCalledWith('before [paste:canonical +25 linjer]after', true))
  expect(postNativePaste).toHaveBeenCalledTimes(1)
  await waitFor(() => expect(screen.queryByText('Indsat tekst · 25 linjer · gemt krypteret')).toBeNull())
})
it('does not send inline or clear the draft when upload fails; explicit retry reuses it', async () => {
  const onSend = jest.fn(async () => {})
  const screen = await render(<Composer config={config} sessionId="one" onSend={onSend} onStop={jest.fn()} />)
  await open(screen)
  await act(async () => { fireEvent.changeText(screen.getByTestId('composer-input'), body) })
  await waitFor(() => expect(screen.getByText('Indsat tekst · 25 linjer · gemt krypteret')).toBeTruthy())
  jest.mocked(postNativePaste).mockRejectedValueOnce(new Error('offline'))
  await act(async () => { fireEvent.press(screen.getByTestId('composer-button')) })
  expect(onSend).not.toHaveBeenCalled()
  expect(screen.getByText('Indsat tekst · 25 linjer · gemt krypteret')).toBeTruthy()
  await act(async () => { fireEvent.press(screen.getByTestId('composer-button')) })
  expect(onSend).toHaveBeenCalledTimes(1)
})
it('an unacknowledged send survives restart and cannot automatically submit twice', async () => {
  const onSend = jest.fn(async () => { throw new Error('receipt lost') })
  let screen = await render(<Composer config={config} sessionId="one" onSend={onSend} onStop={jest.fn()} />)
  await open(screen)
  await act(async () => { fireEvent.changeText(screen.getByTestId('composer-input'), body) })
  await waitFor(() => expect(screen.getByText('Indsat tekst · 25 linjer · gemt krypteret')).toBeTruthy())
  await act(async () => { fireEvent.press(screen.getByTestId('composer-button')) })
  await screen.unmount()
  screen = await render(<Composer config={config} sessionId="one" onSend={onSend} onStop={jest.fn()} />)
  await waitFor(() => expect(screen.getByText('Afsendelsen er uafklaret. Kontrollér samtalen før et nyt forsøg.')).toBeTruthy())
  await act(async () => { fireEvent.press(screen.getByTestId('composer-button')) })
  expect(onSend).toHaveBeenCalledTimes(1)
})
it('removing the inline marker removes its card and cannot upload the removed paste', async () => {
  const onSend = jest.fn(async () => {})
  const screen = await render(<Composer config={config} sessionId="one" onSend={onSend} onStop={jest.fn()} />)
  await open(screen)
  await act(async () => { fireEvent.changeText(screen.getByTestId('composer-input'), body) })
  await waitFor(() => expect(screen.getByText('Indsat tekst · 25 linjer · gemt krypteret')).toBeTruthy())
  await act(async () => { fireEvent.changeText(screen.getByTestId('composer-input'), 'ordinary text') })
  await waitFor(() => expect(screen.queryByText('Indsat tekst · 25 linjer · gemt krypteret')).toBeNull())
  await act(async () => { fireEvent.press(screen.getByTestId('composer-button')) })
  expect(postNativePaste).not.toHaveBeenCalled()
  expect(onSend).toHaveBeenCalledWith('ordinary text')
})
