import { useChatFlow } from '../../hooks/useChatFlow'
export function ProactivePresenceSettings() {
  const { state, setPresencePreferences } = useChatFlow()
  return <fieldset className="settings-mode-group">
    <legend><h4>Velkomst og tilbagekomst</h4></legend>
    <label className="figur-indstilling"><input type="checkbox" checked={!!state.presence_enabled}
      onChange={event => void setPresencePreferences({ presence_enabled: event.target.checked,
        presence_timezone: Intl.DateTimeFormat().resolvedOptions().timeZone })} />
      Vis en kort velkomst på startsiden med mine ventende notifikationer
    </label>
    <p>Højst én velkomst hver fjerde time eller ved en ny dag. Ingen automatisk opgavestart.</p>
    <label>Tidszone <input aria-label="Tidszone" value={state.presence_timezone ?? 'UTC'} readOnly /></label>
    <label>Stille fra <input type="number" min="0" max="23" value={state.quiet_start ?? 22}
      onChange={event => { if (event.target.value) void setPresencePreferences({ quiet_start: Number(event.target.value) }) }} /></label>
    <label>Stille til <input type="number" min="0" max="23" value={state.quiet_end ?? 8}
      onChange={event => { if (event.target.value) void setPresencePreferences({ quiet_end: Number(event.target.value) }) }} /></label>
  </fieldset>
}
