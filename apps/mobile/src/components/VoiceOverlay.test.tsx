import { fireEvent, render } from '@testing-library/react-native'
import { VoiceOverlay } from './VoiceOverlay'

const base = {
  active: true,
  state: 'idle' as const,
  lastProvider: '',
  startListening: jest.fn(),
  stopListening: jest.fn(),
  interrupt: jest.fn(),
  exit: jest.fn(),
}

const wrap = (props: Partial<React.ComponentProps<typeof VoiceOverlay>> = {}) =>
  render(<VoiceOverlay {...base} {...props} />)

describe('VoiceOverlay', () => {
  it('er kun hænderfri og viser ingen push-to-talk-vælger', async () => {
    const { queryByText } = await wrap()
    expect(queryByText('Push-to-talk')).toBeNull()
    expect(queryByText('Hænderfri')).toBeNull()
  })
  // Samtalen er FULDSKÆRM. Et godkendelses-kort der kun bor i chatten er
  // usynligt herinde: man skulle lukke samtalen for at opdage at der
  // overhovedet blev spurgt, og imens stod runnet stille og ventede.
  it('viser en ventende godkendelse inde i samtalen', async () => {
    const onApprove = jest.fn()
    const { getByText } = await wrap({
      approval: { approvalId: 'a1', tool: 'bash', message: 'Må jeg køre den?', detail: 'ls -la' },
      onApprove,
      onDeny: jest.fn(),
    })

    getByText('bash')
    getByText('Jeg venter på dit svar')
    fireEvent.press(getByText('Tillad'))
    expect(onApprove).toHaveBeenCalled()
  })

  it('viser intet kort når der ikke er noget at godkende', async () => {
    const { queryByText } = await wrap()
    expect(queryByText('Tillad')).toBeNull()
    expect(queryByText('Jeg venter på dit svar')).toBeNull()
  })

  // Uden en godkendelse må knapperne ikke kunne kaldes ved et uheld.
  it('afbryder ham når man trykker mens han taler', async () => {
    const interrupt = jest.fn()
    const { getByLabelText } = await wrap({ state: 'speaking', interrupt })
    fireEvent.press(getByLabelText('Afbryd Jarvis'))
    expect(interrupt).toHaveBeenCalled()
  })

  it('kan sende brugeren videre til kamera-kontekst uden at kalde det live vision', async () => {
    const onCameraContext = jest.fn()
    const { getByText, queryByText } = await wrap({ onCameraContext })

    fireEvent.press(getByText('Kamera'))

    expect(onCameraContext).toHaveBeenCalledTimes(1)
    expect(queryByText('Live vision')).toBeNull()
  })
})

it.each([['openai','OpenAI'], ['elevenlabs','ElevenLabs'], ['device','telefonens stemme']])('viser den anvendte stemme fra %s', async (lastProvider, label) => {
  const ui = await wrap({ state:'speaking', lastProvider })
  expect(ui.getByText(new RegExp(label))).toBeTruthy()
})

it('lader mig skrive, genhøre og tage et billede uden at afslutte Live',async()=>{
  const live={phase:'listening',provider:'jarvis',muted:true,hold:jest.fn(),minimize:jest.fn(),
    lines:[{role:'agent',text:'Fandt den.'}],repeat:jest.fn(),write:jest.fn(()=>true)} as any
  const exit=jest.fn(),onCameraContext=jest.fn()
  const ui=await wrap({live,state:'listening',exit,onCameraContext})
  await fireEvent.press(ui.getByText('Vis tekst'))
  expect(ui.getByText('Fandt den.')).toBeTruthy()
  await fireEvent.changeText(ui.getByLabelText('Skriv til Jarvis'),'Hvad tid?')
  await fireEvent.press(ui.getByText('Send'))
  expect(live.write).toHaveBeenCalledWith('Hvad tid?')
  await fireEvent.press(ui.getByText('Gentag'))
  expect(live.repeat).toHaveBeenCalledTimes(1)
  await fireEvent.press(ui.getByText('Kamera'))
  expect(live.hold).toHaveBeenCalledTimes(1)
  expect(live.minimize).toHaveBeenCalledTimes(1)
  expect(onCameraContext).toHaveBeenCalledTimes(1)
  expect(exit).not.toHaveBeenCalled()
})
