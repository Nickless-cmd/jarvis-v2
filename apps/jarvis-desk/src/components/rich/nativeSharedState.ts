import { useState } from 'react'
import { sharedValues, updateShared, type NativeShared } from './nativeShared'

/** Mount this hook in the existing surface owner, above its content-keyed child.
 * It retains values only in that owner's lifetime; it does not persist or fetch.
 * Snapshot restoration, if supplied by existing policy, must pass sharedValues.
 */
export function useNativeShared(spec: NativeShared | undefined, scope: string) {
  const signature = JSON.stringify([scope, spec?.bindings.map(({bind,owner,min,max}) => ({bind,owner,min,max}))])
  const [stored, setStored] = useState<{signature:string; values:Record<string,number>}>({signature,values:{}})
  const state = stored.signature === signature ? stored.values : {}
  // Render-phase adjustment prevents stale values being visible for a frame.
  if (stored.signature !== signature) setStored({signature,values:{}})
  const values = spec ? sharedValues(spec,state) : {}
  const change = (bind:string, value:number) => {
    if (!spec) return
    setStored(previous => {
      const next = updateShared(spec, previous.signature === signature ? previous.values : {},bind,value)
      return next ? {signature,values:next} : previous
    })
  }
  return {values,change,owns:(owner:number,bind:string) => !!spec?.bindings.some(b => b.owner === owner && b.bind === bind)}
}
