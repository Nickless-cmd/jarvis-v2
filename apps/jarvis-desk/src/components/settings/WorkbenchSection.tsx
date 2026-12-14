import { useSettingsResource } from '../../hooks/useSettingsResource'
import { SettingsState, SettingsActionError } from './SettingsState'
import { useState } from 'react'
import { Radio, RotateCcw } from 'lucide-react'
import type { ApiConfig } from '../../lib/api'
import {
  getCheckpoints,
  getOperatorChannel,
  rollbackCheckpoint,
  setOperatorChannel,
} from '../../lib/coworkApi'
import { RuntimeSwitchesSection } from './RuntimeSwitchesSection'

/** Adgang til denne computer og fortryd-runde (6/9-2026).
 *
 *  Operationelle arbejdshandlinger for den aktuelle session. Globale
 *  runtime-kontakter (`env_block`, `bash_sandbox`) er udskilt til
 *  `RuntimeSwitchesSection` i den selvstændige Indstillinger-modal;
 *  `visKontakter` er default `true` for bagudkompatibilitet med tests.
 */
export function WorkbenchSection(
  {
    config,
    sessionId,
    visKontakter = true,
  }: {
    config: ApiConfig | undefined
    sessionId?: string | null
    visKontakter?: boolean
  },
) {
  const channel = useSettingsResource(config, cfg => getOperatorChannel(cfg, sessionId ?? undefined), sessionId ?? '')
  const checkpoints = useSettingsResource(config, cfg => getCheckpoints(cfg, sessionId ?? undefined), sessionId ?? '')
  const kanal = channel.data
  const punkter = checkpoints.data?.punkter ?? []
  const [besked, setBesked] = useState('')
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')
  const change = async (action: () => Promise<unknown>, refresh: () => void) => {
    if (busy) return
    setBusy(true); setActionError(''); setBesked('')
    try { await action(); refresh() }
    catch { setActionError('Handlingen kunne ikke gennemføres. Prøv igen.') }
    finally { setBusy(false) }
  }
  const skiftKanal = (aaben: boolean) => config && change(
    () => setOperatorChannel(config, aaben, sessionId ?? undefined), channel.retry,
  )
  const fortryd = () => config && change(async () => {
    const result = await rollbackCheckpoint(config, sessionId ?? undefined)
    if (result.status !== 'ok') throw new Error('rollback failed')
    setBesked(`Rullet tilbage til ${result.gendannet}`)
  }, checkpoints.retry)

  const timer = kanal?.udloeber_om_s ? Math.round(kanal.udloeber_om_s / 3600) : 0

  return (
    <div className="settings-section workbench-section">
      <h3>Styring af arbejdet</h3>
      <SettingsActionError message={actionError} />
      <SettingsState status={channel.status} label="adgang til denne computer" onRetry={channel.retry} />

      {kanal && <div className={kanal?.open ? 'wb-channel aaben' : 'wb-channel'}>
        <Radio size={14} />
        <div className="wb-channel-text">
          <strong>Adgang til denne computer</strong>
          <span>
            {kanal?.open
              ? `Åben — bash kører på DIN maskine uden godkendelse pr. kald. Lukker om ca. ${timer} t.`
              : 'Lukket — bash kører på serveren.'}
          </span>
        </div>
        <button type="button" disabled={busy} onClick={() => void skiftKanal(!kanal?.open)}>
          {kanal?.open ? 'Luk' : 'Åbn'}
        </button>
      </div>}

      <SettingsState status={checkpoints.status} label="fortrydelsespunkter" onRetry={checkpoints.retry} />
      {checkpoints.data && <div className="wb-checkpoints">
        <div className="wb-row-head">
          <strong>Fortryd redigeringsrunde</strong>
          <button type="button" disabled={busy || punkter.length === 0} onClick={() => void fortryd()}>
            <RotateCcw size={13} /> Fortryd seneste
          </button>
        </div>
        {punkter.length === 0
          ? <div className="cowork-empty">Intet at fortryde i denne session.</div>
          : (
            <ul className="wb-cp-list">
              {punkter.slice(0, 5).map((p) => (
                <li key={p.sha}><code>{p.sha}</code> {p.note}</li>
              ))}
            </ul>
          )}
        {besked && <div className="wb-besked">{besked}</div>}
      </div>}

      {visKontakter && <RuntimeSwitchesSection config={config} />}
    </div>
  )
}
