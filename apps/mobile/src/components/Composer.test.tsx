import { StyleSheet } from 'react-native'
import { act, fireEvent, render, waitFor } from '@testing-library/react-native'
import { Composer } from './Composer'

/**
 * Komponisten har to ÆGTE former: en hvilepille på én række, og en arbejdsform
 * på to rækker med det rigtige tekstfelt. Testene går derfor gennem den samme
 * vej som en finger: tryk på pillen først, skriv derefter. Går man direkte
 * efter feltet, tester man en tilstand brugeren aldrig starter i.
 */
async function openComposer(screen: Awaited<ReturnType<typeof render>>) {
  const rest = screen.queryByTestId('composer-rest')
  if (rest) {
    await act(async () => {
      fireEvent.press(rest)
    })
  }
  await waitFor(() => expect(screen.getByTestId('composer-input')).toBeTruthy())
}

describe('Composer', () => {
  it('starter i hvileformen — ét felt-attrap, intet rigtigt tekstfelt', async () => {
    const screen = await render(<Composer onSend={jest.fn()} onStop={jest.fn()} />)

    expect(screen.getByTestId('composer-rest')).toBeTruthy()
    expect(screen.queryByTestId('composer-input')).toBeNull()
  })

  it('et tryk på hvilepillen åbner arbejdsformen', async () => {
    const screen = await render(<Composer onSend={jest.fn()} onStop={jest.fn()} />)

    await act(async () => {
      fireEvent.press(screen.getByTestId('composer-rest'))
    })

    await waitFor(() => expect(screen.getByTestId('composer-input')).toBeTruthy())
    expect(screen.queryByTestId('composer-rest')).toBeNull()
  })

  it('bærer Puls-mærket i hvileformen — ikke de gamle streger', async () => {
    // Bjørn 20/9-2026: «dit ikon i stedet for stregerne i composer».
    // Værd at låse: et ikon-bytte er ellers kun synligt hvis man åbner appen
    // og kigger, så en tilbagerulning ville kunne ske uden at nogen opdagede
    // det. Testen fanger formen — ikke om den er pæn.
    const screen = await render(<Composer onSend={jest.fn()} onStop={jest.fn()} />)

    expect(screen.getByTestId('puls-ikon')).toBeTruthy()
  })

  it('viser mærket naar feltet er tomt, og pilen naar der er tekst', async () => {
    const screen = await render(<Composer onSend={jest.fn()} onStop={jest.fn()} />)
    await openComposer(screen)

    // Tomt felt: knappen er «start samtale» — mærket staar der.
    expect(screen.getByTestId('puls-ikon')).toBeTruthy()

    await act(async () => {
      screen.getByTestId('composer-input').props.onChangeText('Hej')
    })

    // Tekst: handlingen er nu «send», og pilen afløser mærket. Mærket er ikke
    // et send-ikon — det er samtale-ikonet, og de to må ikke blandes sammen.
    await waitFor(() => expect(screen.queryByTestId('puls-ikon')).toBeNull())
  })

  it('trims input, sends it, and clears the field', async () => {
    const onSend = jest.fn()
    const screen = await render(<Composer onSend={onSend} onStop={jest.fn()} />)
    await openComposer(screen)

    await act(async () => {
      screen.getByTestId('composer-input').props.onChangeText('  Hej Jarvis  ')
    })
    await waitFor(() => expect(screen.getByTestId('composer-input').props.value).toBe('  Hej Jarvis  '))
    await act(async () => {
      fireEvent.press(screen.getByTestId('composer-button'))
    })

    expect(onSend).toHaveBeenCalledWith('Hej Jarvis')
    await waitFor(() => expect(screen.getByTestId('composer-input').props.value).toBe(''))
  })

  it('keeps the draft when async send fails', async () => {
    const onSend = jest.fn().mockRejectedValue(new Error('session create failed'))
    const screen = await render(<Composer onSend={onSend} onStop={jest.fn()} />)
    await openComposer(screen)

    await act(async () => {
      screen.getByTestId('composer-input').props.onChangeText('Hej Jarvis')
    })
    await act(async () => {
      fireEvent.press(screen.getByTestId('composer-button'))
    })

    expect(onSend).toHaveBeenCalledWith('Hej Jarvis')
    expect(screen.getByTestId('composer-input').props.value).toBe('Hej Jarvis')
  })

  it('under et svar: tomt felt = stop', async () => {
    const onSend = jest.fn()
    const onStop = jest.fn()
    // `working` holder arbejdsformen åben af sig selv — man skal kunne afbryde
    // uden først at røre komponisten.
    const screen = await render(<Composer working onSend={onSend} onStop={onStop} />)
    await waitFor(() => expect(screen.getByTestId('composer-input')).toBeTruthy())
    expect(screen.queryByTestId('composer-rest')).toBeNull()
    expect(screen.getByTestId('composer-button').props.accessibilityLabel).toBe('Stop svar')
    await act(async () => { fireEvent.press(screen.getByTestId('composer-button')) })
    expect(onStop).toHaveBeenCalledTimes(1)
    expect(onSend).not.toHaveBeenCalled()
  })

  // 19/9-2026 (Claude Desktop §6, som desk): man kan skrive videre mens han
  // svarer — beskeden lægges i kø af ChatScreen og sendes bagefter.
  it('under et svar: står der tekst, lægger knappen den i kø i stedet for at stoppe', async () => {
    const onSend = jest.fn()
    const onStop = jest.fn()
    const screen = await render(<Composer working onSend={onSend} onStop={onStop} />)
    await waitFor(() => expect(screen.getByTestId('composer-input')).toBeTruthy())
    await act(async () => { screen.getByTestId('composer-input').props.onChangeText('Hej') })
    await waitFor(() => expect(screen.getByTestId('composer-button').props.accessibilityLabel).toBe('Læg i kø'))
    await act(async () => { fireEvent.press(screen.getByTestId('composer-button')) })
    expect(onSend).toHaveBeenCalledWith('Hej')
    expect(onStop).not.toHaveBeenCalled()
  })

  it('does not send blank or disabled input', async () => {
    const onSend = jest.fn()
    const screen = await render(<Composer disabled onSend={onSend} onStop={jest.fn()} />)
    await openComposer(screen)

    await act(async () => {
      screen.getByTestId('composer-input').props.onChangeText('   ')
    })
    await waitFor(() => expect(screen.getByTestId('composer-input').props.value).toBe('   '))
    await act(async () => {
      fireEvent.press(screen.getByTestId('composer-button'))
    })
    await act(async () => {
      screen.getByTestId('composer-input').props.onChangeText('Hej')
    })
    await waitFor(() => expect(screen.getByTestId('composer-input').props.value).toBe('Hej'))
    await act(async () => {
      fireEvent.press(screen.getByTestId('composer-button'))
    })

    expect(onSend).not.toHaveBeenCalled()
  })

  it('en vedhæftning holder arbejdsformen åben uden fokus', async () => {
    const screen = await render(
      <Composer
        onSend={jest.fn()}
        onStop={jest.fn()}
        attachments={[{ id: '1', uri: 'file:///a.png', name: 'a.png', mime: 'image/png' }]}
      />
    )

    expect(screen.queryByTestId('composer-rest')).toBeNull()
    await waitFor(() => expect(screen.getByTestId('composer-input')).toBeTruthy())
  })

  it('viser en chip pr. vedhæftning og kan fjerne én ad gangen', async () => {
    const onRemove = jest.fn()
    const screen = await render(
      <Composer
        onSend={jest.fn()}
        onStop={jest.fn()}
        onRemoveAttachment={onRemove}
        attachments={[
          { id: 'a', uri: 'file:///a.png', name: 'a.png', mime: 'image/png' },
          { id: 'b', uri: 'file:///b.zip', name: 'b.zip', mime: 'application/zip' }
        ]}
      />
    )

    expect(screen.getByTestId('attach-chip-a')).toBeTruthy()
    expect(screen.getByTestId('attach-chip-b')).toBeTruthy()

    await act(async () => { fireEvent.press(screen.getByLabelText('Fjern b.zip')) })
    expect(onRemove).toHaveBeenCalledWith('b')
  })

  it('viser upload-progress og fejl direkte på billed-thumbnail', async () => {
    const screen = await render(
      <Composer
        onSend={jest.fn()}
        onStop={jest.fn()}
        attachments={[
          { id: 'a', uri: 'file:///a.png', name: 'a.png', mime: 'image/png', status: 'uploading', progress: 45 },
          { id: 'b', uri: 'file:///b.png', name: 'b.png', mime: 'image/png', status: 'error' }
        ]}
      />
    )

    expect(screen.getByText('45%')).toBeTruthy()
    expect(screen.getByText('Fejl')).toBeTruthy()
  })

  it('kan sende med KUN vedhæftninger og ingen tekst', async () => {
    const onSend = jest.fn()
    const screen = await render(
      <Composer
        onSend={onSend}
        onStop={jest.fn()}
        attachments={[{ id: 'a', uri: 'file:///a.png', name: 'a.png', mime: 'image/png' }]}
      />
    )
    await act(async () => { fireEvent.press(screen.getByTestId('composer-button')) })
    expect(onSend).toHaveBeenCalledWith('')
  })

  it('model-navnet og tilladelses-ikonet bærer ingen badge — kun tekst og ikon', async () => {
  // Bjørn 28/9-2026: «fjern den grå badge rundt om model vælger ... Og det
  // samme med permissions ikon fjern badge rundt om så det kun er ikon som
  // diktator ikonet.» Begge havde `backgroundColor: bg3` + borderRadius 17 —
  // en flade der gjorde dem til knapper ved siden af to andre knapper.
  const screen = await render(
    <Composer
      onSend={jest.fn()}
      onStop={jest.fn()}
      modelLabel="V4 Flash"
      onPressModel={jest.fn()}
      permission="ask"
      onPressPermission={jest.fn()}
    />
  )
  await openComposer(screen)
  for (const id of ['composer-model', 'composer-permission']) {
    const stil = StyleSheet.flatten(screen.getByTestId(id).props.style) ?? {}
    expect(stil.backgroundColor).toBeUndefined()
    expect(stil.borderRadius).toBeUndefined()
  }
})

it('viser permissions og model — research er flyttet til plus-menuen', async () => {
    const screen = await render(
      <Composer
        onSend={jest.fn()}
        onStop={jest.fn()}
        modelLabel="DeepSeek V4 Flash"
        onPressModel={jest.fn()}
        permission="ask"
        onPressPermission={jest.fn()}
      />
    )
    await openComposer(screen)

    expect(screen.getByTestId('composer-permission')).toBeTruthy()
    expect(screen.getByTestId('composer-model')).toBeTruthy()
    // Research bor nu i plus-menuen (Bjørn 28/9-2026: «research flyttet til
    // plus menu»). Dukker den op her igen, er den havnet to steder.
    expect(screen.queryByTestId('composer-research')).toBeNull()
    // Model-navnet er TEKST nu — som desk' pille — saa det kan laeses.
    expect(screen.getByText('DeepSeek V4 Flash')).toBeTruthy()
  })

  it('bruger mikrofon til diktering og bølge til samtale', async () => {
    const onDictate = jest.fn()
    const onConversation = jest.fn()
    const screen = await render(
      <Composer onSend={jest.fn()} onStop={jest.fn()} onDictate={onDictate} onConversation={onConversation} />
    )

    await act(async () => { fireEvent.press(screen.getByLabelText('Dikter')) })
    await act(async () => { fireEvent.press(screen.getByLabelText('Start samtale')) })

    expect(onDictate).toHaveBeenCalledTimes(1)
    expect(onConversation).toHaveBeenCalledTimes(1)
  })

  it('viser permissions som et ikon og har ikke Chat/Code-badget', async () => {
    const onPressPermission = jest.fn()
    const screen = await render(
      <Composer
        onSend={jest.fn()}
        onStop={jest.fn()}
        permission="ask"
        onPressPermission={onPressPermission}
      />
    )
    await openComposer(screen)

    expect(screen.queryByText('Chat')).toBeNull()
    expect(screen.queryByText('Code')).toBeNull()
    await act(async () => { fireEvent.press(screen.getByTestId('composer-permission')) })

    expect(screen.getByTestId('icon-ShieldCheck')).toBeTruthy()
    expect(onPressPermission).toHaveBeenCalledTimes(1)
  })
})

describe('Composer: tekst udefra', () => {
  it('lægger delt tekst TIL det man har skrevet — ikke i stedet for', async () => {
    const screen = await render(
      <Composer onSend={jest.fn()} onStop={jest.fn()} indsaet={{ tekst: '', n: 0 }} />
    )
    await openComposer(screen)
    await act(async () => {
      fireEvent.changeText(screen.getByTestId('composer-input'), 'jeg står')
    })
    await act(async () => {
      screen.rerender(
        <Composer onSend={jest.fn()} onStop={jest.fn()} indsaet={{ tekst: 'Jeg er her: Aarhus', n: 1 }} />
      )
    })
    expect(screen.getByTestId('composer-input').props.value).toBe('jeg står\nJeg er her: Aarhus')
  })

  it('indsætter SAMME tekst igen — tælleren er signalet, ikke strengen', async () => {
    const screen = await render(
      <Composer onSend={jest.fn()} onStop={jest.fn()} indsaet={{ tekst: '', n: 0 }} />
    )
    await openComposer(screen)
    for (const n of [1, 2]) {
      await act(async () => {
        screen.rerender(
          <Composer onSend={jest.fn()} onStop={jest.fn()} indsaet={{ tekst: 'kl. 9', n }} />
        )
      })
    }
    expect(screen.getByTestId('composer-input').props.value).toBe('kl. 9\nkl. 9')
  })

  it('rører ikke feltet uden et nyt signal', async () => {
    const screen = await render(
      <Composer onSend={jest.fn()} onStop={jest.fn()} indsaet={{ tekst: 'noget', n: 4 }} />
    )
    await openComposer(screen)
    const foer = screen.getByTestId('composer-input').props.value
    await act(async () => {
      screen.rerender(
        <Composer onSend={jest.fn()} onStop={jest.fn()} indsaet={{ tekst: 'noget', n: 4 }} />
      )
    })
    expect(screen.getByTestId('composer-input').props.value).toBe(foer)
  })

  it('lægger dikteret tekst i kladden uden at sende', async () => {
    const onSend = jest.fn()
    const screen = await render(
      <Composer onSend={onSend} onStop={jest.fn()} indsaet={{ tekst: '', n: 0 }} />
    )
    await openComposer(screen)
    await fireEvent.changeText(screen.getByTestId('composer-input'), 'eksisterende')
    await act(async () => {
      screen.rerender(
        <Composer onSend={onSend} onStop={jest.fn()} indsaet={{ tekst: 'dikteret tekst', n: 1 }} />
      )
    })
    expect(screen.getByTestId('composer-input').props.value).toBe('eksisterende\ndikteret tekst')
    expect(onSend).not.toHaveBeenCalled()
  })
})

it.each([false, true])('holder diktering, samtale og afsendelse adskilt i companion (kode %s)', async code => {
  const companion = { code, online:true, status:'Klar', begin:jest.fn(), access:jest.fn() }
  const onConversation = jest.fn()
  const onDictate = jest.fn()
  const onSend = jest.fn()
  const props = { companion, onDictate, onConversation, onSend, onStop:jest.fn() }
  const ui = await render(<Composer {...props}/>)
  await act(async () => { await fireEvent.press(ui.getByLabelText('Tal med Jarvis')) })
  expect(onConversation).toHaveBeenCalledTimes(1)
  await act(async () => { await fireEvent.changeText(ui.getByTestId('composer-input'), 'Min kladde') })
  expect(ui.queryByLabelText('Tal med Jarvis')).toBeNull()
  await act(async () => { await fireEvent.press(ui.getByLabelText('Dikter')) })
  expect(onDictate).toHaveBeenCalledTimes(1)
  await ui.rerender(<Composer {...props} dictationState="recording"/>)
  expect(ui.queryByLabelText('Send')).toBeNull()
  await ui.rerender(<Composer {...props} attachments={[{id:'p', name:'foto.png', uri:'file:///foto.png', mime:'image/png', status:'error'}]}/>)
  await act(async () => { await fireEvent.press(ui.getByLabelText('Vis foto.png')) })
  expect(ui.getByLabelText('Luk billedvisning')).toBeTruthy()
  await act(async () => { await fireEvent.press(ui.getByLabelText('Luk billedvisning')) })
  await act(async () => { await fireEvent.press(ui.getByLabelText('Send')) })
  expect(onSend).not.toHaveBeenCalled()
  expect(ui.getByTestId('composer-input').props.value).toBe('Min kladde')
})
