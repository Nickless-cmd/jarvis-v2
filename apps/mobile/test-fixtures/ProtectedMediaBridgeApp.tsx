/** Explicit isolated Android test entry. Never imported by the production app. */
import React, { useState } from 'react'
import { Pressable, Text, View } from 'react-native'
import { registerRootComponent } from 'expo'
import * as FileSystem from 'expo-file-system/legacy'
import { AuthProvider, useAuth } from '../src/state/AuthContext'
import { hentBeskyttetMedie } from '../src/lib/protectedMediaCache'

import { AuthImage } from '../src/components/AuthImage'

const base = 'http://127.0.0.1:18321/'
const dir = `${FileSystem.cacheDirectory}jarvis-protected-media-native/`
const file = `${dir}protected-fixture.bin`

function Fixture() {
  const { config, loading, signInWithToken, signOut } = useAuth()
  const [image, setImage] = useState(false)
  const [batch, setBatch] = useState('idle')
  const [result, setResult] = useState('idle')
  const run = (action: () => Promise<void>) => { void action().catch(() => setResult('error')) }
  const begin = () => {
    if (!config) return
    setBatch('waiting')
    const requests = [0,1,2,3].map(i=>hentBeskyttetMedie(config,'/attachments/image/slow'+i,'sample.png'))
    void Promise.allSettled(requests).then(results=>setBatch(results.every(r=>r.status==='rejected')?'cancelled':'unexpected-success'))
  }
  return <View style={{padding:36,backgroundColor:'#eef5f3',flex:1}}>
    <Text testID="state">{loading ? 'loading' : config ? 'signed-in' : 'signed-out'}</Text>
    <Text testID="result">{result}</Text>
    <Pressable testID="login" onPress={() => run(async () => { await signInWithToken(base, 'fixture-token'); setResult('login-ok') })}><Text>Login</Text></Pressable>
    <Pressable testID="account-b" onPress={() => run(async () => { await signInWithToken(base, 'fixture-token-b'); setResult('account-b-ok') })}><Text>Account B</Text></Pressable>
    <Pressable testID="origin-b" onPress={() => run(async () => { await signInWithToken('http://127.0.0.1:18322/', 'fixture-token-b'); setResult('origin-b-ok') })}><Text>Origin B</Text></Pressable>
    <Pressable testID="logout" onPress={() => run(async () => { await signOut(); setResult('logout-ok') })}><Text>Logout</Text></Pressable>
    <Pressable testID="seed" onPress={() => run(async () => { await FileSystem.makeDirectoryAsync(dir, { intermediates: true }); await FileSystem.writeAsStringAsync(file, 'fixture'); setResult('seeded') })}><Text>Seed</Text></Pressable>
    <Pressable testID="check" onPress={() => run(async () => { setResult((await FileSystem.getInfoAsync(file)).exists ? 'file-present' : 'file-absent') })}><Text>Check</Text></Pressable>
    <Pressable testID="download" onPress={() => run(async () => { if (!config) throw new Error('signed out'); try { await hentBeskyttetMedie(config, '/media', 'fixture.png'); setResult('unexpected-download') } catch { setResult('download-denied') } })}><Text>Download</Text></Pressable>
    <Pressable testID="queue" onPress={begin}><Text>Queue</Text></Pressable>
    <Text testID="batch">{batch}</Text>
    <Pressable testID="files" onPress={()=>run(async()=>{
      const files=await FileSystem.readDirectoryAsync(dir).catch(()=>[])
      setResult('files-'+files.length)
    })}><Text>Files</Text></Pressable>
    <Pressable testID="image" onPress={()=>setImage(v=>!v)}><Text>Show image</Text></Pressable>
    {image && config && <AuthImage config={config} url="/attachments/image/local" navn="local" style={{width:160,height:160}} testID="rendered"/>}
  </View>
}

function App() { return <AuthProvider><Fixture /></AuthProvider> }
registerRootComponent(App)
