import { useEffect, useState } from 'react'
import { freshCaption } from '../lib/liveLink'
import { VoiceThread } from './VoiceThread'
import { Animated, KeyboardAvoidingView, Platform, Modal, Pressable, StyleSheet, Text, View } from 'react-native'
import type { useCompanionVoice } from '../screens/useCompanionVoice'
import { Camera, Mic, MicOff, X } from 'lucide-react-native'
import type { VoiceState } from '../lib/useVoiceConversation'
import { ApprovalCard, type ApprovalViewModel } from './ApprovalCard'
import { VoiceOrb } from './VoiceOrb'
import { providerTitle } from '../lib/voicePreferences'
import { voiceStatusCopy } from '../lib/voiceUiState'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { useI18n } from '../i18n/I18nContext'

/** Samtale-mode. Push-to-talk: hold kuglen. Hænderfri: den lytter selv videre. */

export interface VoiceOverlayProps {
  live?: ReturnType<typeof useCompanionVoice>['live']
  active: boolean
  state: VoiceState
  /** 0..1 — hvor kraftigt der tales lige nu. En Animated.Value og ikke et tal:
   *  niveauet opdateres mange gange i sekundet, og at rendre skærmen så tit for
   *  at puste en kugle op ville koste mere end den er værd. */
  level?: Animated.Value
  /** Hvorfor det gik i stå. Tom = intet at melde. */
  problem?: string
  /** Hvad han er i gang med lige nu — «kører bash», «læser fil». Et svar med
   *  værktøjskald har LANG tavshed hvor der intet er at læse op, fordi der
   *  endnu ikke er skrevet et ord. Uden noget at se på ligner den tavshed en
   *  fejl; med den ser man at der arbejdes. */
  workingStep?: string | null
  background?: boolean
  lastProvider: string
  lastTranscriber?: string
  code?: boolean
  startListening: () => void
  stopListening: () => void
  interrupt: () => void
  exit: () => void
  /** En godkendelse der venter. Samtalen er FULDSKÆRM, så et kort der kun bor i
   *  chatten er usynligt herinde — man skulle lukke samtalen for at se at der
   *  overhovedet blev spurgt om noget, og imens stod runnet stille. */
  approval?: ApprovalViewModel | null
  onApprove?: () => void
  onDeny?: () => void
  onCameraContext?: () => void
}

export function VoiceOverlay(p: VoiceOverlayProps) {
  const tokens = useTheme()
  const s = useStyles(makes)
  const { t } = useI18n()
  const live = p.live
  const [reading,read]=useState(false)
  const [draft,change]=useState('')
  useEffect(()=>{ if(!p.active || !live){read(false);change('')} },[p.active,!!live])
  const gpt = live?.provider === 'jarvis'
  const opening = live?.phase === 'connecting'
  const failed = live?.phase === 'failed'
  const busy = opening || p.state === 'transcribing' || p.state === 'thinking'

  const tap = () => {
    if (live?.paused) { live.pause(); return }
    if (live && failed) { void live.retry(); return }
    if (live && p.state !== 'speaking') { void live.toggle(); return }
    if (p.state === 'speaking') { p.interrupt(); return }
    if (p.state === 'listening') p.stopListening()
    else if (!busy) p.startListening()
  }

  const providerLabel = p.lastProvider === 'elevenlabs' ? 'ElevenLabs'
    : p.lastProvider === 'openai' ? 'OpenAI'
    : p.lastProvider === 'edge' ? 'edge-tts'
      : p.lastProvider === 'device' ? 'telefonens stemme' : ''

  const copy = voiceStatusCopy({ state: p.state, canInterrupt: p.state === 'speaking' }, t)

  const hint = p.state === 'speaking' && (p.lastProvider === 'elevenlabs' || p.lastProvider === 'openai')
    ? t('voice.speaking.handsFree') : copy.hint

  // Kuglen giver plads når der skal træffes en beslutning. Den skal stadig
  // være der — det er den samme samtale — men den skal ikke fylde mest.
  const asking = Boolean(p.approval && p.onApprove && p.onDeny)

  const showText=reading && live && !failed && !asking
  const caption=showText && live.caption ? freshCaption(live.lines,live.caption) : live?.caption
  if(p.active && live?.minimized && !failed && !asking){
    const status=live.paused?'Pause':live.muted?'Mikrofon slukket':opening?'Forbinder …':'Mikrofon tændt'
    return <View style={s.bar}>
      <Pressable onPress={live.expand} accessibilityRole="button" style={s.cameraBtn}>
        <Text style={s.cameraText}>Til samtale · {status}</Text>
      </Pressable>
      {!live.paused && <Pressable onPress={live.hold} hitSlop={8} accessibilityRole="button">
        <Text style={s.cameraText}>Pause</Text>
      </Pressable>}
      <Pressable onPress={p.exit} hitSlop={12} accessibilityRole="button" accessibilityLabel={t('voice.close')}>
        <X size={24} color={tokens.color.fg1}/>
      </Pressable>
    </View>
  }
  return (
    <Modal visible={p.active} transparent={false} animationType="fade" onRequestClose={p.exit}>
      <KeyboardAvoidingView style={s.screen} behavior={Platform.OS==='ios'?'padding':undefined}>
        <View style={s.top}>
          <Text style={s.context}>{p.code ? 'Jarvis · Code' : 'Jarvis · Chat'}{live ? '  ·  Live' : ''}</Text>
          {live && !failed && <>
            <Pressable onPress={()=>read(!reading)} hitSlop={8} accessibilityRole="button">
              <Text style={s.cameraText}>{reading?'Vis kugle':'Vis tekst'}</Text>
            </Pressable>
            <Pressable onPress={live.minimize} hitSlop={8} accessibilityRole="button"><Text style={s.cameraText}>Til chat</Text></Pressable>
          </>}
          <Pressable onPress={p.exit} hitSlop={16} accessibilityRole="button" accessibilityLabel={t('voice.close')}>
            <X size={24} color={tokens.color.fg2} strokeWidth={2} />
          </Pressable>
        </View>

        <View style={[s.middle,!!showText && s.compact]}>
          {showText ? <VoiceThread live={live} draft={draft} change={change}/> : <Pressable
            onPress={tap} disabled={busy || asking}
            accessibilityRole="button"
            accessibilityLabel={p.state === 'speaking' ? t('voice.interruptJarvis') : t('voice.talk')}
          >
            <VoiceOrb state={p.state} level={p.level} size={asking ? 128 : 232} />
          </Pressable>}
          <Text style={s.state}>{asking ? t('voice.waitingApproval') : opening ? (gpt ? 'Forbinder til Jarvis Live…' : 'Forbinder til Jesper…') :
            live?.paused ? 'Samtalen er på pause' : failed ? 'Opkaldet er lukket' : live?.muted && p.state === 'listening' ? 'Mikrofon slået fra' :
            copy.primary || copy.action}</Text>
          {!asking && p.background ? (
            <Text style={[s.step,!!showText && s.compactStep]} numberOfLines={2} accessibilityLiveRegion="polite">
              {p.workingStep || 'Arbejder i baggrunden'}{live?.paused || live?.muted ? '' : ' · Du kan tale videre'}
            </Text>
          ) : !asking && p.workingStep && (p.state === 'thinking' || p.state === 'speaking') ? (
            <Text style={s.step} numberOfLines={2}>{p.workingStep}</Text>
          ) : null}
          {!asking && caption ? <Text style={[s.step,!!showText && s.compactStep]} numberOfLines={3}>{caption}</Text> : null}
          {p.problem ? <Text style={s.problem}>{p.problem}</Text> : null}
          {asking && p.approval ? (
            <View style={s.approval}>
              <ApprovalCard
                approval={p.approval}
                onApprove={() => p.onApprove?.()}
                onDeny={() => p.onDeny?.()}
              />
            </View>
          ) : null}
        </View>

        <View style={[s.bottom, !!showText && s.compact]}>
          <View style={s.controls}>
          {live && !failed && !opening && !asking && !live.paused && live.lines.some(x=>x.role==='agent') && (
            <Pressable onPress={live.repeat} accessibilityRole="button" style={s.cameraBtn}><Text style={s.cameraText}>Gentag</Text></Pressable>
          )}
          {showText && p.state==='speaking' && <Pressable onPress={p.interrupt} accessibilityRole="button" style={s.cameraBtn}>
            <Text style={s.cameraText}>Afbryd Jarvis</Text>
          </Pressable>}
          {live && !failed && !opening && !asking && (
            <Pressable onPress={live.pause} accessibilityRole="button" style={s.cameraBtn}>
              <Text style={s.cameraText}>{live.paused ? 'Fortsæt samtalen' : 'Sæt på pause'}</Text>
            </Pressable>
          )}
          {live && !failed && !opening && !live.paused && (
            <Pressable onPress={live.toggle} accessibilityRole="button" style={s.cameraBtn}>
              {live.muted ? <MicOff size={17} color={tokens.color.fg1} /> : <Mic size={17} color={tokens.color.fg1} />}
              <Text style={s.cameraText}>{live.muted ? 'Slå mikrofon til' : 'Slå mikrofon fra'}</Text>
            </Pressable>
          )}
          {live && failed && <>
            <Pressable onPress={live.retry} accessibilityRole="button" style={s.cameraBtn}>
              <Text style={s.cameraText}>Ring op igen</Text>
            </Pressable>
            <Pressable onPress={live.classic} accessibilityRole="button" style={s.cameraBtn}>
              <Text style={s.cameraText}>Brug klassisk samtale</Text>
            </Pressable>
          </>}
          {p.onCameraContext && !failed && !opening ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={t('voice.cameraContext')}
              onPress={()=>{live?.hold();live?.minimize();p.onCameraContext?.()}}
              style={s.cameraBtn}
            >
              <Camera size={16} color={tokens.color.fg1} strokeWidth={1.9} />
              <Text style={s.cameraText}>{t('voice.camera')}</Text>
            </Pressable>
          ) : null}
          </View>
          {p.lastTranscriber ? <Text style={s.hint}>Talegenkendelse · {providerTitle(p.lastTranscriber)}</Text> : null}
          {showText ? null : live ? <>
            <Text style={s.hint}>{gpt ? 'Jarvis Live · OpenAI GPT-Live 1.2' : 'Jesper · ElevenLabs Speech Engine'}</Text>
            {live.restricted && <Text style={s.hint}>Chatværktøjer · flere i delt Code fra Desk</Text>}
            {live.full && <Text style={s.hint}>Alle tilladte værktøjer</Text>}
            {!opening && !failed && <Text style={s.hint}>{live.muted ? 'Du er på lydløs' : 'Tal ind over mig for at afbryde'}</Text>}
          </> : <Text style={s.hint}>{hint}{providerLabel ? `  ·  ${providerLabel}` : ''}</Text>}
        </View>
      </KeyboardAvoidingView>
    </Modal>
  )
}

const makes = (tokens: Theme) => StyleSheet.create({
  screen: { flex: 1, backgroundColor: tokens.color.bg0, paddingTop: 52, paddingBottom: 34 },
  compactStep:{marginTop:0},
  compact:{gap:10,paddingVertical:8},
  bar:{position:'absolute',top:54,alignSelf:'center',flexDirection:'row',alignItems:'center',gap:14,zIndex:15,
    backgroundColor:tokens.color.bg2,borderRadius:28,paddingVertical:6,paddingRight:16,elevation:8},
  controls:{flexDirection:'row',flexWrap:'wrap',alignItems:'center',justifyContent:'center',gap:8},
  top: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingHorizontal: 22 },
  context: { fontWeight: '600', fontSize: 15, color: tokens.color.fg1 },
  middle: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 26 },
  state: { color: tokens.color.fg2, fontSize: 15, minHeight: 20 },
  step: {
    color: tokens.color.fg3, fontSize: 13, marginTop: -14,
    textAlign: 'center', paddingHorizontal: 40,
  },
  problem: {
    color: tokens.color.warn, fontSize: 13.5, lineHeight: 20,
    textAlign: 'center', paddingHorizontal: 40,
  },
  approval: { width: '100%', paddingHorizontal: 18 },
  bottom: { alignItems: 'center', gap: 14, paddingHorizontal: 24 },
  cameraBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
    paddingVertical: 8,
    paddingHorizontal: 16,
    borderRadius: 999,
    backgroundColor: tokens.color.bg2
  },
  cameraText: { color: tokens.color.fg1, fontSize: 13, fontWeight: '700' },
  hint: { color: tokens.color.fg3, fontSize: 12, textAlign: 'center' },
})
