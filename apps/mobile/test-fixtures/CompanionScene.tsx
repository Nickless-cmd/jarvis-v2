import React, { useState } from 'react'
import { Text, View, StatusBar, Keyboard } from 'react-native'
import { registerRootComponent } from 'expo'
import { CompanionStage, Header } from '../src/companion/CompanionStage'
import { SafeAreaProvider } from 'react-native-safe-area-context'
import { Access } from '../src/companion/Sheet'
import { Composer } from '../src/components/Composer'
import { useKeyboardHeight } from '../src/lib/useKeyboardHeight'

const weather = { city: 'Svendborg', now: 4.8, feels: 0.4, description: 'Spredte skyer', at: 1, hours: [] }
function Scene() {
  const [home, set] = useState(true)
  const [access, open] = useState(false)
  const [code, mode] = useState(false)
  const [bottom, measure] = useState(106)
  const keyboard = useKeyboardHeight()
  return (
    <SafeAreaProvider>
      <View style={{ flex: 1, backgroundColor: '#0b1011' }}>
        <StatusBar hidden />
        <CompanionStage
          home={home}
          active
          bottom={bottom + keyboard}
          header={
            <Header
              home={home}
              code={code}
              initial="B"
              menu={() => open(true)}
              profile={() => open(true)}
              back={() => {
                Keyboard.dismiss()
                set(true)
              }}
              mode={(c) => {
                set(false)
                mode(c)
              }}
            />
          }
          greeting="Godmorgen, Bjørn"
          intro="Du har en halv time inden cykelturen. Det holder tørt, men tag handskerne med."
          weather={weather}
          onWeather={() => set(false)}
          news="Nyt fra Rejseplanen"
          description="Svar om adgang til deres API"
          inbox={() => set(false)}
          subject="Cykelturen til Tved"
          resume={() => set(false)}
        >
          <Text style={{ color: '#a5b2b1', fontSize: 12, marginTop: 54, textAlign: 'center' }}>
            {code ? 'Jarvis · Desk & PWA' : 'I dag'}
          </Text>
        </CompanionStage>
        <View
          onLayout={(e) => measure(e.nativeEvent.layout.height)}
          style={{ position: 'absolute', bottom: keyboard, left: 0, right: 0 }}
        >
          <Composer
            working={false}
            onStop={() => {}}
            onSend={() => {}}
            companion={{
              code,
              begin: () => set(false),
              status: 'vågen',
              online: true,
              access: () => open(true),
            }}
          />
        </View>
        {access && <Access close={() => open(false)} />}
      </View>
    </SafeAreaProvider>
  )
}
registerRootComponent(Scene)
