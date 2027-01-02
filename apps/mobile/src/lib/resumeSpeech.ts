import type { ApiConfig } from './types'

// Keep the existing RTC audio route. The player owns the short-lived file
// and removes it on natural completion, interruption, or a decoding error.
export async function resumeSpeech(config:ApiConfig,provider:'openai'|'elevenlabs',text:string,signal:AbortSignal){
  const {synthesizeTtsToFile}=require('./voiceApi') as typeof import('./voiceApi')
  const {forgetSpeech,playSpeech}=require('./speechPlayback') as typeof import('./speechPlayback')
  const {uri}=await synthesizeTtsToFile(config,text,signal,provider)
  if(signal.aborted){forgetSpeech(uri);return}
  const player=playSpeech(uri)
  signal.addEventListener('abort',player.cancel,{once:true})
  try{
    if(!await player.done && !signal.aborted)throw Error('Kunne ikke afspille svaret.')
  }finally{signal.removeEventListener('abort',player.cancel)}
}
