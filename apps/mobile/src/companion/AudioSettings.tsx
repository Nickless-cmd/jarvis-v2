import { useEffect, useRef, useState } from 'react'
import { AppState, Pressable, Switch, Text, View } from 'react-native'
import { RecordingPresets, useAudioRecorder } from 'expo-audio'
import { useTheme } from '../theme/ThemeContext'
import { type ApiConfig } from '../lib/types'
import { type AudioChoices, audioChoices, saveAudioChoices, providerTitle } from '../lib/voicePreferences'
import { stopReading } from '../lib/readAloud'
import { checkInterruption } from '../lib/interruptionCheck'
import { liveCheck } from '../lib/liveCheck'
import { checkAudio } from '../lib/audioCheck'
import { Choice, Sheet } from './Sheet'

export function AudioSettings({ config, code, close, back, busy }: {
  config: ApiConfig; code: boolean; close: () => void; back: () => void; busy: boolean
}) {
  const { color } = useTheme()
  const [values, set] = useState<AudioChoices>()
  const [note, status] = useState('')
  const [testing, test] = useState(false)
  const [saving, save] = useState(false)
  const pending = useRef<AbortController | null>(null)
  const recorder = useAudioRecorder({
    ...RecordingPresets.HIGH_QUALITY,
    numberOfChannels: 1,
    android: { ...RecordingPresets.HIGH_QUALITY.android, audioSource: 'voice_recognition' },
  })

  const monitor = useAudioRecorder({
    ...RecordingPresets.HIGH_QUALITY,
    isMeteringEnabled: true,
    android: { ...RecordingPresets.HIGH_QUALITY.android, audioSource: 'voice_communication' },
  })

  const cancel = () => {
    pending.current?.abort()
    pending.current = null
    status('')
    test(false)
  }
  useEffect(() => {
    let current = true
    void audioChoices(config).then(v => { if (current) set(v) })
    const sub = AppState.addEventListener('change', state => {
      if (state === 'background') cancel()
    })
    return () => { current = false; pending.current?.abort(); sub.remove() }
  }, [config])
  useEffect(() => { if (busy) cancel() }, [busy])
  const choose = async (value: AudioChoices) => {
    if (saving || testing) return
    save(true)
    status('')
    try { await saveAudioChoices(config, value); set(value) }
    catch { status('Kunne ikke gemme valget på telefonen. Prøv igen.') }
    finally { save(false) }
  }
  const engine = values?.liveProvider ?? 'jesper'
  const vendor = engine === 'jarvis' ? 'OpenAI' : 'ElevenLabs'
  const run = async (mic: boolean | 'interrupt' | 'live') => {
    if (!values || busy || saving || pending.current) return
    stopReading()
    const c = new AbortController()
    pending.current = c
    test(true)
    const report = (text: string) => {
      if (pending.current === c) status(text)
    }
    const result = mic === 'live' ? await liveCheck(config, code, c, report, engine) : mic === 'interrupt'
      ? await checkInterruption(config, values.voice, monitor, c, report)
      : await checkAudio(config, values, code, mic ? recorder : null, c, report)
    if (pending.current === c) { pending.current = null; status(result); test(false) }
  }

  const title = { fontSize: 16, fontWeight: '600' as const, color: color.fg1, marginTop: 16, marginBottom: 8 }
  const body = { fontSize: 14, lineHeight: 20, color: color.fg2, marginTop: 8 }
  const options = (field: 'voice' | 'input', label: string) => (
    <View>
      <Text style={title}>{label}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 7 }}>
        {(['auto', 'elevenlabs', 'openai', 'local'] as const).map(name => {
          if (field === 'voice' && name === 'local') return null
          const selected = values?.[field] === name
          const text = name === 'local' ? 'Lokalt' : providerTitle(name)
          return <Pressable key={name} accessibilityRole="radio" accessibilityLabel={label + ' · ' + text}
            accessibilityState={{ checked: selected }} disabled={!values || saving || testing}
            onPress={() => values && void choose({ ...values, [field]: name })}
            style={({ pressed }) => ({ borderRadius: 22, minHeight: 43, justifyContent: 'center', paddingHorizontal: 13,
              backgroundColor: selected ? color.accent : color.bg3, opacity: pressed ? .7 : 1 })}>
            <Text style={{ color: selected ? color.onAccent : color.fg1, fontWeight: '600', fontSize: 14 }}>{text}</Text>
          </Pressable>
        })}
      </View>
    </View>
  )
  return <Sheet title="Tale og lyd" eyebrow={code ? 'Jarvis · Code' : 'Jarvis · Chat'} close={close} back={back}>
    <View style={{ flexDirection:'row',alignItems:'center',justifyContent:'space-between',marginTop:10 }}>
      <Text style={{...title,marginTop:8,flex:1}}>Livesamtale</Text>
      <Switch accessibilityLabel="Livesamtale" value={!!values?.live} disabled={!values || testing || saving}
        trackColor={{true:color.accent}} onValueChange={live => values && void choose({...values,live})} />
    </View>
    <View style={{ flexDirection:'row', flexWrap:'wrap', gap:8 }}>
      {(['jesper','jarvis'] as const).map(id => {
        const selected = engine === id
        const label = id === 'jarvis' ? 'Jarvis Live' : 'Jesper'
        return <Pressable key={id} accessibilityRole="radio" accessibilityLabel={label}
          accessibilityState={{checked:selected}} disabled={!values || saving || testing}
          onPress={() => values && void choose({...values,liveProvider:id})}
          style={({pressed}) => ({ minHeight:46, paddingHorizontal:18, justifyContent:'center', borderRadius:23,
            backgroundColor:selected ? color.accent : color.bg3, opacity:pressed ? .7 : 1 })}>
          <Text style={{color:selected ? color.onAccent : color.fg1, fontSize:15, fontWeight:'600'}}>{label}</Text>
        </Pressable>
      })}
    </View>
    <Text style={body}>{engine === 'jarvis' ? 'GPT-Live 1.2 · dansk AI-stemme' : 'ElevenLabs Speech Engine · standard'}</Text>
    <Text style={body}>Under opkald får {vendor} løbende mikrofonlyd og svartekst. Tal ind over stemmen for at afbryde. Jarvis bruger den åbne samtale i Chat eller Code.</Text>
    {values?.live && !code && <>
      <View style={{ flexDirection:'row',alignItems:'center',justifyContent:'space-between',marginTop:6 }}>
        <Text style={{ ...title,marginTop:8,flex:1 }}>Alle tilladte værktøjer i Chat</Text>
        <Switch accessibilityLabel="Alle tilladte værktøjer i Chat" value={!!values.fullTools}
          disabled={testing || saving} trackColor={{true:color.accent}}
          onValueChange={fullTools => void choose({...values,fullTools})} />
      </View>
      <Text style={body}>Gælder kun liveopkald. Adgang i Desk og krav om godkendelse gælder stadig.</Text>
    </>}
    {values?.live && code && <Text style={body}>Code følger den aktive delte samtale i Desk.</Text>}
    {testing ? <Choice title="Stop lydprøve" action={cancel} /> :
      <Choice title={engine === 'jarvis' ? 'Prøv Jarvis Live' : 'Prøv live med Jesper'} disabled={saving || !values || busy} action={() => void run('live')} />}
    {busy || note ? <Text accessibilityLiveRegion="polite" style={{ ...body,color:color.fg1 }}>
      {busy ? 'Vent til samtalen er ledig.' : note}</Text> : null}
    <Text style={body}>Sig »hej Jarvis« efter forbindelsen er åbnet. Under prøven får {vendor} lyd i op til 26 sekunder. Ingen beskeder sendes til Chat eller Code.</Text>
    {options('voice', 'Oplæsning')}
    <Text style={body}>{values?.voice === 'auto' ? 'ElevenLabs med OpenAI som reserve.' :
      'Jarvis sender teksten til ' + providerTitle(values?.voice ?? 'auto') + '.'} Telefonens stemme kan tage over ved fejl.</Text>
    {values?.live && <Text style={body}>Valgene her gælder oplæsning, diktering og klassisk samtale.</Text>}
    {options('input', 'Talegenkendelse')}
    <Text style={body}>{values?.input === 'local' ? 'Lyden behandles kun på din Jarvis-server.' :
      values?.input === 'auto' ? 'Jarvis sender lyd til OpenAI. Ved fejl prøver den ElevenLabs og derefter lokal genkendelse.' :
      values ? 'Jarvis sender lyd til ' + providerTitle(values.input) + '.' : 'Henter valg…'}</Text>
    <Text style={title}>Lydprøve</Text>
    <Text style={body}>Med mikrofonen sendes få sekunders rumlyd til den valgte talegenkendelse. Ved »Afbryd Jarvis« bliver optagelsen på telefonen. Ingen prøver sendes til samtalen.</Text>
    {busy || note ? <Text accessibilityLiveRegion="polite" style={{ ...body, color: color.fg1 }}>
      {busy ? 'Vent til samtalen er ledig.' : note}</Text> : null}
    {testing ? <Choice title="Stop lydprøve" action={cancel} /> : <>
      <Choice title="Test uden mikrofon" disabled={saving || !values || busy} action={() => void run(false)} />
      <Choice secondary title="Test med mikrofon" disabled={saving || !values || busy} action={() => void run(true)} />
      <Choice secondary title="Afbryd Jarvis" disabled={saving || !values || busy} action={() => void run('interrupt')} />
    </>}
  </Sheet>
}
