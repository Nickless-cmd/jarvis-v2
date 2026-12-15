import { useEffect, useRef, useState } from 'react'
import { hentGenoptagelsesVarsel } from '../lib/apiClient'
import { skalSpoergeOmVarsel } from '../lib/genoptagelsesVarsel'
import type { ApiConfig } from '../lib/types'
import type { useStream } from '../state/StreamContext'

export function useGenoptagelsesVarsel(config: ApiConfig | null, sessionId: string | null | undefined, status: ReturnType<typeof useStream>['state']['status']) {
  // ── Varslet om arbejde der aldrig blev faerdigt ────────────────────────
  // Her, i ChatScreen, fordi App holder BEGGE skaerme monteret (skjult, ikke
  // unmountet) — saa effekten koerer uanset om han staar paa Snak eller
  // Arbejde. I desk laa den tilsvarende inde i en komponent der KUN var
  // monteret paa én flade, og fire rettelser gik til noget der ikke var paa
  // skaermen. Her er antagelsen pinnet i en test.
  //
  // HVORNAAR der spoerges bor i `lib/genoptagelsesVarsel` — den regel har
  // taget fejl fire gange og hoerer ikke hjemme flettet ind i en effekt.
  //
  // Bjørn 28/9-2026, anden runde: banneret blev FOERST fjernet, fordi traaden
  // selv skriver markoeren («Dit forrige run-segment sluttede foer opgaven var
  // faerdig»). Men det stod i TOPPEN af skaermen, hvor det skubbede traaden ned
  // under den svaevende header og gav en haard kant. Nu staar det OVER
  // KOMPONISTEN — samme sted som desks banner har staaet siden 25/9 — og
  // hverken skubber traaden eller ligger i headerens spor.
  const [genoptagelse, setGenoptagelse] =
    useState<{ reason: string; message: string; continuing: boolean } | null>(null)
  const varselSpurgtRef = useRef<string | null>(null)
  const varselForrigeStatusRef = useRef<string>('')

  useEffect(() => {
    const forrige = varselForrigeStatusRef.current
    varselForrigeStatusRef.current = status
    const sid = sessionId ?? null
    const beslutning = skalSpoergeOmVarsel({
      forrige, status: status, sessionId: sid,
      alleredeSpurgt: varselSpurgtRef.current,
    })
    if (beslutning.nulstil) varselSpurgtRef.current = null
    if (!beslutning.spoerg || !config || !sid) return
    varselSpurgtRef.current = sid
    let afbrudt = false
    hentGenoptagelsesVarsel(config, sid)
      .then((v) => { if (!afbrudt && v?.notice?.message) setGenoptagelse(v.notice) })
      .catch(() => {
        // Kan vi ikke spoerge, maa samtalen ikke gaa i staa — men lad os kunne
        // spoerge igen naeste gang sessionen aabnes.
        varselSpurgtRef.current = null
      })
    return () => { afbrudt = true }
  }, [config, sessionId, status])

  // Et nyt spoergsmaal rydder varslet: det handlede om den FORRIGE tur.
  useEffect(() => {
    if (status === 'working') setGenoptagelse(null)
  }, [status])

  return [genoptagelse, setGenoptagelse] as const
}
