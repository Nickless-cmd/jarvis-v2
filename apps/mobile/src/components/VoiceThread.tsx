import { useRef } from 'react'
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native'
import type { useCompanionVoice } from '../screens/useCompanionVoice'
import { useStyles, type Theme } from '../theme/ThemeContext'

type Live=NonNullable<ReturnType<typeof useCompanionVoice>['live']>

export function VoiceThread({live,draft,change}:{live:Live;draft:string;change:(s:string)=>void}){
  const s=useStyles(styles)
  const scroll=useRef<ScrollView>(null)
  const bottom=useRef(true)
  const ready=!live.paused && !live.blocked && live.phase!=='connecting'
  function send(){
    if(ready && live.write(draft))change('')
  }
  return <View style={s.body}>
    <ScrollView ref={scroll} style={s.lines} keyboardShouldPersistTaps="handled"
      onScroll={({nativeEvent:e})=>{bottom.current=e.contentSize.height-e.contentOffset.y-e.layoutMeasurement.height<48}}
      onContentSizeChange={()=>{if(bottom.current)scroll.current?.scrollToEnd({animated:false})}}>
      {!live.lines.length && <Text style={s.label}>Tal eller skriv til Jarvis</Text>}
      {live.lines.map((line,i)=><View key={i} style={line.role==='user'?s.you:s.jarvis}>
        <Text style={s.label}>{line.role==='user'?'Du':'Jarvis'}</Text>
        <Text selectable style={s.text}>{line.text}</Text>
      </View>)}
    </ScrollView>
    <View style={s.row}>
      <TextInput value={draft} maxLength={4000} onChangeText={change} accessibilityLabel="Skriv til Jarvis"
        placeholder="Skriv til Jarvis" placeholderTextColor={s.label.color} style={[s.text,s.input]}
        returnKeyType="send" onSubmitEditing={send}/>
      <Pressable onPress={send} disabled={!ready || !draft.trim()} accessibilityRole="button"
        style={[s.send,(!ready || !draft.trim()) && s.dim]}><Text style={s.text}>Send</Text></Pressable>
    </View>
  </View>
}

const styles=(t:Theme)=>StyleSheet.create({
  body:{flex:1,width:'100%',paddingHorizontal:18,gap:8},
  lines:{flex:1},
  text:{fontSize:16,lineHeight:22,color:t.color.fg1},
  label:{fontSize:13,fontWeight:'600',color:t.color.fg2,marginBottom:4},
  jarvis:{paddingVertical:12},
  you:{alignSelf:'flex-end',maxWidth:'88%',backgroundColor:t.color.bg2,padding:12,borderRadius:18,marginVertical:6},
  row:{flexDirection:'row',gap:8,alignItems:'center'},
  input:{flex:1,paddingHorizontal:14,minHeight:46,backgroundColor:t.color.bg2,borderRadius:22},
  send:{minHeight:46,paddingHorizontal:14,justifyContent:'center',backgroundColor:t.color.bg2,borderRadius:22},
  dim:{opacity:0.5},
})
