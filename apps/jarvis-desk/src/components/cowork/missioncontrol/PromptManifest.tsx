import { useCallback, useEffect, useState } from 'react'
import type { ApiConfig } from '../../../lib/api'
import { getMcPromptManifest, type McPromptManifest } from '../../../lib/missionControlApi'
import { ListeTilstand } from '../../feedback/ListeTilstand'

/** Hvad lageret indeholder — deduplicerede prompt-sektioner, ture og runder.
 *
 *  ## Hvorfor den findes (2/12-2026)
 *
 *  `visible_prompt_manifest` skrev til tre tabeller fra 2/12, men `status()`
 *  havde ingen kalder: lageret var læsbart for koden og usynligt for ejeren.
 *  Bjørn: observabiliteten skal være tilgængelig i Mission Control og må ikke
 *  blive en skjult mekanisme. Denne flade er den kalder.
 *
 *  ## Hvorfor tallene vises som tre niveauer
 *
 *  Sektioner / ture / runder er ikke tre varianter af samme tal: sektionerne er
 *  DEDUPLIKERET indhold, turene er én version pr. tur, runderne er ét manifest
 *  pr. modelrunde. Skrives de sammen, kan man ikke se om dedupliceringen virker.
 *
 *  ## Hvad fladen IKKE påstår
 *
 *  Den viser ikke et deduplicerings-forhold. `status()` giver antal unikke
 *  sektioner, men ikke hvor mange sektions-pladser de fyldte — så et «X sparet»
 *  ville være opfundet. Vil man se besparelsen, skal `status()` udvides med
 *  `SUM(antal sektioner pr. tur)`, og det er en anden opgave.
 */
export function PromptManifest({ config }: { config: ApiConfig | undefined }) {
  const [data, setData] = useState<McPromptManifest | null>(null)
  const [loading, setLoading] = useState(true)
  // `catch → tom kasse` ville gøre «lageret er nyt» og «ruten svarer ikke» ens.
  const [fejl, setFejl] = useState(false)

  const hent = useCallback(() => {
    if (!config) return
    setLoading(true)
    getMcPromptManifest(config, 10)
      .then((r) => { setData(r); setFejl(false) })
      .catch(() => setFejl(true))
      .finally(() => setLoading(false))
  }, [config])

  useEffect(() => { hent() }, [hent])

  const seneste = data?.seneste ?? []
  const antalSektioner = data?.sektioner?.antal ?? 0

  if (loading || fejl || !data?.ok || antalSektioner === 0) {
    return (
      <ListeTilstand
        henter={loading} fejl={fejl} navn="prompt-manifestet"
        antal={antalSektioner} tomTekst="Lageret har ikke skrevet endnu."
        onIgen={fejl ? hent : null}
      />
    )
  }

  const ture = data.ture ?? 0
  const runder = data.runder ?? 0

  return (
    <div className="mc-prompt-manifest">
      <div className="mc-prompt-totals">
        <div>
          <span className="mc-prompt-num">{fmtNum(antalSektioner)}</span>
          <span className="mc-prompt-lbl">sektioner (unikt indhold)</span>
        </div>
        <div>
          <span className="mc-prompt-num">{fmtNum(ture)}</span>
          <span className="mc-prompt-lbl">ture</span>
        </div>
        <div>
          <span className="mc-prompt-num">{fmtNum(runder)}</span>
          <span className="mc-prompt-lbl">modelrunder</span>
        </div>
        <div>
          <span className="mc-prompt-num">{fmtNum(data.sektioner?.tegn ?? 0)}</span>
          <span className="mc-prompt-lbl">tegn i lageret</span>
        </div>
      </div>

      <p className="settings-hint">
        Samme sektionstekst gemmes én gang, uanset hvor mange ture den indgår i.
        Rekonstruktion er derfor deterministisk: hash peger på tekst der stadig findes.
      </p>

      {seneste.length > 0 && (
        <div className="mc-prompt-runs">
          <div className="mc-prompt-runs-head">
            <span>Seneste ture</span>
            <span className="mc-prompt-lbl">{fmtNum(seneste.length)} vist</span>
          </div>
          {seneste.map((t) => (
            <div key={t.run_id} className="mc-prompt-run">
              <span className="mc-mono mc-prompt-rid" title={t.run_id}>
                {kort(t.run_id)}
              </span>
              <span className="mc-prompt-model">{t.model || '?'}</span>
              <span className="mc-prompt-val mc-mono">{fmtNum(t.total_chars ?? 0)} tegn</span>
              <span className="mc-prompt-tid mc-mono">{(t.created_at || '').slice(11, 16)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function fmtNum(n: number): string {
  return new Intl.NumberFormat('da-DK').format(Math.round(n))
}

/** `visible-63b3727adf8d4d1295e44d4309aa4d33` → `visible-63b3727a` — nok til at
 *  skelne ture i listen, og hele id'et står i `title`. */
function kort(runId: string): string {
  const s = String(runId || '')
  const bindestreg = s.indexOf('-')
  if (bindestreg < 0) return s.slice(0, 16)
  return `${s.slice(0, bindestreg)}-${s.slice(bindestreg + 1, bindestreg + 9)}`
}
