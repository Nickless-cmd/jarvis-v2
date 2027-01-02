import { freshWatch, utteranceStep } from './voiceActivity'

/** WebRTC hints. Unsupported constraints remain optional on a device. */
export const speechInput = {echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}

/** Estimate room level before speech starts. Freeze the gate during the
 * utterance so a pause in a soft sentence doesn't pull the threshold up.
 * Keep the original one-second thinking pause and use hysteresis at the end. */
export function speechGate(alreadySpeaking=false) {
  let watch = {...freshWatch(), sawSpeech:alreadySpeaking}
  let threshold = alreadySpeaking ? -40 : -33
  let floor:number|undefined
  let last=0
  let silenceSince:number|undefined
  return (db:number, now:number) => {
    const value=Number.isFinite(db) ? Math.max(-75,Math.min(db,0)) : -75
    if (!watch.sawSpeech && watch.onset == null) {
      // Ignore the recorder's uninitialised (-160) and all-zero samples.
      if(db<=-100 && floor==null){
        silenceSince ??= now
        if(now-silenceSince>=250)threshold=-48
      } else if (db > -100 && value <= threshold) {
        const alpha=1-Math.exp(-Math.max(0,now-last)/600)
        floor=floor==null ? value : floor+(value-floor)*(value<floor ? .8 : alpha)
        threshold=Math.max(-51, Math.min(-29, floor+9))
      }
    }
    last=now
    const r=utteranceStep(watch,value,now,{
      speechDb:threshold-(watch.sawSpeech || watch.onset!=null ? 3 : 0),onsetMs:80,silenceMs:1000,
    })
    watch=r.watch
    return {talking:watch.sawSpeech,starting:watch.onset!=null,ended:r.ended}
  }
}
