import { act, render, waitFor } from '@testing-library/react-native'
import { AppState, Text } from 'react-native'
import { useProtectedMedia } from './useProtectedMedia'

const config = { apiBaseUrl: 'https://example.test/', authToken: 'token' }
const load = jest.fn()

function Probe() {
  const state = useProtectedMedia(config, '/attachments/image/one', 'one.png', load)
  return <Text>{state.local || (state.failed ? 'unavailable' : 'loading')}</Text>
}

beforeEach(() => { jest.useFakeTimers(); load.mockReset() })
afterEach(() => jest.useRealTimers())

it('clears a visible file when its next authorization is denied', async () => {
  load.mockResolvedValueOnce('cached-file').mockRejectedValueOnce(new Error('403'))
  const view = await render(<Probe />)
  await waitFor(() => expect(view.getByText('cached-file')).toBeTruthy())
  await act(async () => { jest.advanceTimersByTime(5000); await Promise.resolve() })
  await waitFor(() => expect(view.getByText('unavailable')).toBeTruthy())
  expect(view.queryByText('cached-file')).toBeNull()
  expect(load).toHaveBeenCalledTimes(2)
})

it('stops showing media after its bounded validation window', async () => {
  load.mockResolvedValue('authorized')
  const view = await render(<Probe />)
  await waitFor(() => expect(view.getByText('authorized')).toBeTruthy())
  await act(async () => { jest.advanceTimersByTime(30000); await Promise.resolve() })
  expect(view.queryByText('authorized')).toBeNull()
  expect(view.getByText('unavailable')).toBeTruthy()
})

it('keeps the original source on successful reauthorization and hides on timeout', async () => {
  load.mockResolvedValueOnce('original').mockResolvedValueOnce('fresh-copy')
    .mockImplementationOnce(() => new Promise(() => {}))
  const view = await render(<Probe />)
  await waitFor(() => expect(view.getByText('original')).toBeTruthy())
  await act(async () => { jest.advanceTimersByTime(5000); await Promise.resolve() })
  expect(view.getByText('original')).toBeTruthy()
  await act(async () => { jest.advanceTimersByTime(5000); await Promise.resolve() })
  expect(view.getByText('original')).toBeTruthy()
  await act(async () => { jest.advanceTimersByTime(2000); await Promise.resolve() })
  expect(view.queryByText('original')).toBeNull()
})

it('hides the copy when the application is backgrounded', async () => {
  let stateChange!: (state: 'background') => void
  const listener = jest.spyOn(AppState, 'addEventListener').mockImplementation((_event, callback) => {
    stateChange = callback as typeof stateChange
    return { remove: jest.fn() }
  })
  load.mockResolvedValue('authorized')
  const view = await render(<Probe />)
  await waitFor(() => expect(view.getByText('authorized')).toBeTruthy())
  await act(async () => { stateChange('background') })
  expect(view.queryByText('authorized')).toBeNull()
  expect(view.getByText('unavailable')).toBeTruthy()
  listener.mockRestore()
})

it('re-authorizes after returning and never revives a late background response', async () => {
  let change!: (state:'background'|'active') => void
  const spy = jest.spyOn(AppState, 'addEventListener').mockImplementation((_event, fn) => {
    change = fn as typeof change
    return {remove: jest.fn()}
  })
  let resolve!: (value:string) => void
  load.mockImplementationOnce(()=>new Promise<string>(r=>{resolve=r})).mockResolvedValueOnce('new-file')
  try {
    const v = await render(<Probe />)
    await act(async()=>change('background'))
    await act(async()=>change('active'))
    await act(async()=>resolve('stale-file'))
    expect(v.queryByText('stale-file')).toBeNull()
    expect(v.getByText('new-file')).toBeTruthy()
    expect(load).toHaveBeenCalledTimes(2)
  } finally {spy.mockRestore()}
})
