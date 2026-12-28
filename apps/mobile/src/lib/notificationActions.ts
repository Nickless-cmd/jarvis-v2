import type { PushData } from './push'

export const OPEN_RUN_ACTION_ID = 'jarvis-open-run'
export const STOP_RUN_ACTION_ID = 'jarvis-stop-run'
/**
 * Legacy-id'er fra dengang godkendelses-push havde Godkend/Afvis-knapper.
 * De vises ALDRIG længere og handleren ignorerer dem (se push.ts): en
 * godkendelse må kun ske inde i appen, hvor handlingen vises først.
 * Konstanterne står kun tilbage, så gamle notifikationer på enheden
 * genkendes eksplicit i stedet for at falde igennem ved et uheld.
 */
export const APPROVE_ACTION_ID = 'jarvis-approve'
export const DENY_ACTION_ID = 'jarvis-deny'

export interface NotificationAction {
  title: string
  pressAction: { id: string; launchActivity?: string }
  input?: { allowFreeFormInput: boolean; placeholder: string }
}

export function notificationActionsFor(data: Pick<PushData, 'kind' | 'run_id' | 'request_id'>): NotificationAction[] {
  if (data.kind === 'run_in_progress') {
    return [
      { title: 'Åbn', pressAction: { id: OPEN_RUN_ACTION_ID, launchActivity: 'default' } },
      { title: 'Stop', pressAction: { id: STOP_RUN_ACTION_ID } }
    ]
  }
  if (data.kind === 'approval_requested') {
    // Kun «Åbn»: ingen Godkend/Afvis og intet fritekst-input på selve
    // notifikationen. Beslutningen tages inde i appen (Arbejde → Godkend),
    // hvor handlingen vises, før der kan siges ja. launchActivity åbner
    // appen også fra baggrund/låseskærm; uden den fyrer kun et
    // ACTION_PRESS-event, som baggrunds-handleren ikke kan åbne fra.
    return [{ title: 'Åbn', pressAction: { id: OPEN_RUN_ACTION_ID, launchActivity: 'default' } }]
  }
  return []
}
