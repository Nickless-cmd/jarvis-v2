import { useState } from 'react'
import { useSettingsResource } from '../../hooks/useSettingsResource'
import { SettingsActionError, SettingsState } from './SettingsState'
import type { ApiConfig } from '../../lib/api'
import { getRuntimeSwitches, setRuntimeSwitch } from '../../lib/coworkApi'

/** Globale runtime-kontakter (owner-only). Udskilt fra WorkbenchSection, så
 *  globale systemindstillinger bor i Indstillinger-modalen, mens de
 *  session-bundne arbejdshandlinger (adgang til denne computer og fortryd)
 *  bliver på Arbejdsområde-fladen. */
export function RuntimeSwitchesSection({ config }: { config: ApiConfig | undefined }) {
  const switches = useSettingsResource(config, getRuntimeSwitches)
  const kontakter = switches.data
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')

  const skiftKontakt = async (navn: 'bash_sandbox' | 'env_block', on: boolean) => {
    if (!config || busy) return
    setBusy(true)
    setActionError('')
    try {
      await setRuntimeSwitch(config, navn, on)
      switches.retry()
    } catch {
      setActionError('Handlingen kunne ikke gennemføres. Prøv igen.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="settings-section workbench-section runtime-switches-section">
      <h3>Runtime-kontakter</h3>
      <SettingsActionError message={actionError} />
      <SettingsState status={switches.status} label="arbejdsindstillinger" onRetry={switches.retry} />
      {kontakter && (
        <div className="wb-switches">
          <label>
            <input
              type="checkbox"
              disabled={busy}
              checked={kontakter.env_block.tændt}
              onChange={(e) => void skiftKontakt('env_block', e.target.checked)}
            />
            Vis Jarvis arbejdsmappe, Git-gren og ugemte ændringer
          </label>
          <label title={kontakter.bash_sandbox.note}>
            <input
              type="checkbox"
              disabled={busy}
              checked={kontakter.bash_sandbox.tændt}
              onChange={(e) => void skiftKontakt('bash_sandbox', e.target.checked)}
            />
            Begræns terminalkommandoer med en sandkasse
            <span className="settings-hint"> — {kontakter.bash_sandbox.note}</span>
          </label>
        </div>
      )}
    </div>
  )
}
