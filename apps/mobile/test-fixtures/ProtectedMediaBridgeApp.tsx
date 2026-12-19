/** Explicit isolated Android test entry. Never imported by the production app. */
import React, { useState } from 'react'
import { Pressable, Text, View } from 'react-native'
import { registerRootComponent } from 'expo'
import * as FileSystem from 'expo-file-system/legacy'
import { AuthProvider, useAuth } from '../src/state/AuthContext'
import { hentBeskyttetMedie } from '../src/lib/protectedMediaCache'

const base = 'http://127.0.0.1:18321/'
const dir = `${FileSystem.cacheDirectory}jarvis-protected-media-native/`
const file = `${dir}protected-fixture.bin`

function Fixture() {
  const { config, loading, signInWithToken, signOut } = useAuth()
  const [result, setResult] = useState('idle')
  const run = (action: () => Promise<void>) => { void action().catch(() => setResult('error')) }
  return <View>
    <Text testID="state">{loading ? 'loading' : config ? 'signed-in' : 'signed-out'}</Text>
    <Text testID="result">{result}</Text>
    <Pressable testID="login" onPress={() => run(async () => { await signInWithToken(base, 'fixture-token'); setResult('login-ok') })}><Text>Login</Text></Pressable>
    <Pressable testID="account-b" onPress={() => run(async () => { await signInWithToken(base, 'fixture-token-b'); setResult('account-b-ok') })}><Text>Account B</Text></Pressable>
    <Pressable testID="origin-b" onPress={() => run(async () => { await signInWithToken('http://127.0.0.1:18322/', 'fixture-token-b'); setResult('origin-b-ok') })}><Text>Origin B</Text></Pressable>
    <Pressable testID="logout" onPress={() => run(async () => { await signOut(); setResult('logout-ok') })}><Text>Logout</Text></Pressable>
    <Pressable testID="seed" onPress={() => run(async () => { await FileSystem.makeDirectoryAsync(dir, { intermediates: true }); await FileSystem.writeAsStringAsync(file, 'fixture'); setResult('seeded') })}><Text>Seed</Text></Pressable>
    <Pressable testID="check" onPress={() => run(async () => { setResult((await FileSystem.getInfoAsync(file)).exists ? 'file-present' : 'file-absent') })}><Text>Check</Text></Pressable>
    <Pressable testID="download" onPress={() => run(async () => { if (!config) throw new Error('signed out'); try { await hentBeskyttetMedie(config, '/media', 'fixture.png'); setResult('unexpected-download') } catch { setResult('download-denied') } })}><Text>Download</Text></Pressable>
  </View>
}

function App() { return <AuthProvider><Fixture /></AuthProvider> }
registerRootComponent(App)
