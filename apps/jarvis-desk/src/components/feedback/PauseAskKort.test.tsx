import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { PauseAskKort } from './PauseAskKort'
import { steerRun } from '../../lib/api'

const state = vi.hoisted(() => ({
  turSessionId: 's', activeRunId: 'run', status: 'working', blocks: [] as unknown[],
}))
vi.mock('../../hooks/useStream', () => ({ useStream: () => ({ ...state }) }))
vi.mock('../../hooks/useSettings', () => ({ useSettings: () => ({ settings: {apiBaseUrl:'local',authToken:null} }) }))
vi.mock('../../lib/api', () => ({ steerRun: vi.fn() }))

const question = (id: string) => ({
  type:'tool_use', name:'pause_and_ask', id, status:'done',
  result: JSON.stringify({kind:'pause_and_ask',question:'Hvor?',options:['Her']}),
})
const send = () => fireEvent.click(screen.getByText('Send svar'))

beforeEach(() => {
  vi.mocked(steerRun).mockReset().mockResolvedValue(undefined)
  state.status = 'working'
})

it('bevarer fritekst ved fejl og reconnect, ignorerer andre sessioner og skelner ens spørgsmål', async () => {
  state.blocks = [question('one')]
  const view = render(<PauseAskKort sessionId="other" />)
  expect(screen.queryByText('Hvor?')).toBeNull()
  view.rerender(<PauseAskKort sessionId="s" />)
  fireEvent.change(screen.getByRole('textbox'), {target:{value:'I køkkenet'}})
  vi.mocked(steerRun).mockRejectedValueOnce(new Error('net'))
  send()
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(steerRun).toHaveBeenCalledTimes(1)
  state.status = 'reconnecting'
  view.rerender(<PauseAskKort sessionId="s" />)
  expect(screen.getByText('Afventer forbindelse …')).toBeDisabled()
  state.status = 'working'
  view.rerender(<PauseAskKort sessionId="s" />)
  expect(screen.getByRole('textbox')).toHaveValue('I køkkenet')
  send()
  await waitFor(() => expect(screen.queryByText('Hvor?')).toBeNull())
  expect(vi.mocked(steerRun).mock.calls.map(call => call.slice(1))).toEqual([
    ['run', 'I køkkenet', 'ask:one'], ['run', 'I køkkenet', 'ask:one'],
  ])
  state.blocks = [...state.blocks,question('two')]
  view.rerender(<PauseAskKort sessionId="s" />)
  expect(screen.getByRole('textbox')).toHaveValue('')
  fireEvent.click(screen.getByRole('button',{name:'luk'}))
  await waitFor(() => expect(screen.queryByText('Hvor?')).toBeNull())
  expect(steerRun).toHaveBeenCalledTimes(3)
  expect(steerRun).toHaveBeenLastCalledWith(expect.anything(), 'run', 'Lukket uden svar — fortsæt som du vurderer bedst.', 'ask:two')
})

it('deler ventende afsendelse mellem views og starter ingen ny tur ved stop eller udløb', async () => {
  state.blocks = [question('three')]
  let confirm!: () => void
  vi.mocked(steerRun).mockReturnValueOnce(new Promise<void>(resolve => { confirm = resolve }))
  const view = render(<PauseAskKort sessionId="s" />)
  fireEvent.click(screen.getByText('Her'))
  send()
  view.rerender(<PauseAskKort key="code" sessionId="s" />)
  expect(screen.getByText('Sender …')).toBeDisabled()
  expect(screen.getByRole('button',{name:'luk'})).toBeDisabled()
  await act(async () => confirm())
  expect(screen.queryByText('Hvor?')).toBeNull()
  state.blocks = [question('four')]
  state.status = 'done'
  view.rerender(<PauseAskKort sessionId="s" />)
  expect(screen.queryByText('Hvor?')).toBeNull()
  state.status = 'working'
  view.rerender(<PauseAskKort sessionId="s" />)
  vi.mocked(steerRun).mockRejectedValueOnce({statusCode:404})
  fireEvent.click(screen.getByText('Her'))
  send()
  await waitFor(() => expect(screen.queryByText('Hvor?')).toBeNull())
  expect(steerRun).toHaveBeenCalledTimes(2)
})

it('gentager ikke et modstridende svar eller luk efter 409', async () => {
  state.blocks = [question('conflict')]
  vi.mocked(steerRun).mockRejectedValueOnce({statusCode:409})
  render(<PauseAskKort sessionId="s" />)
  fireEvent.click(screen.getByText('Her'))
  send()
  expect(await screen.findByRole('alert')).toHaveTextContent('allerede modtaget')
  expect(screen.queryByText('Send svar')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Luk' }))
  expect(screen.queryByRole('alert')).toBeNull()
  expect(steerRun).toHaveBeenCalledTimes(1)
})

it.each([404, 410])('bevarer et sent svar lokalt efter HTTP %i uden at gensende', async statusCode => {
  const id = 'deadline-' + statusCode
  state.blocks = [question(id)]
  const view = render(<PauseAskKort sessionId="s" />)
  let expire!: () => void
  vi.mocked(steerRun).mockReturnValueOnce(new Promise<void>((_, reject) => {
    expire = () => reject({ statusCode })
  }))
  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Brug mit arkiv' } })
  send()
  state.status = 'done'
  state.blocks = []
  view.rerender(<PauseAskKort sessionId="s" />)
  await act(async () => expire())
  expect(screen.getByRole('alert')).toHaveTextContent('ikke bekræftet')
  expect(screen.getByRole('textbox', { name: 'Svar uden kvittering' })).toHaveValue('Brug mit arkiv')
  expect(screen.queryByText('Send svar')).toBeNull()
  expect(steerRun).toHaveBeenCalledTimes(1)
  expect(steerRun).toHaveBeenCalledWith(expect.anything(), 'run', 'Brug mit arkiv', 'ask:' + id)
  view.rerender(<PauseAskKort sessionId="other" />)
  expect(screen.queryByDisplayValue('Brug mit arkiv')).toBeNull()
  state.status = 'working'
  state.blocks = [question(id + '-next')]
  view.rerender(<PauseAskKort sessionId="s" />)
  expect(screen.getByRole('textbox')).toHaveValue('')
  expect(screen.queryByRole('alert')).toBeNull()
})

it('viser ingen kladde når krydset falder efter fristen', async () => {
  state.blocks = [question('late-dismiss')]
  vi.mocked(steerRun).mockRejectedValueOnce({ statusCode: 404 })
  render(<PauseAskKort sessionId="s" />)
  fireEvent.click(screen.getByRole('button', { name: 'luk' }))
  await waitFor(() => expect(screen.queryByText('Hvor?')).toBeNull())
  expect(screen.queryByRole('alert')).toBeNull()
  expect(steerRun).toHaveBeenCalledTimes(1)
})
