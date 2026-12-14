import { useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { MissionControl, type CoworkExtras, type Tab } from './MissionControl'
import { MissionControlForside } from './MissionControlForside'
import type { ApiConfig } from '../../../lib/api'
import type { ActiveAgent, QueueItem } from '../../../lib/coworkApi'
import type { CoworkKilder } from '../../../hooks/useCoworkData'
import { emitZone } from '../../../lib/coworkZone'

/** Forsiden er standard; de ni eksisterende visninger ligger som detalje bag den.
 *  Kun én af dem er monteret ad gangen, så der ikke polles dobbelt. */
export function MissionControlSide(props: {
  config: ApiConfig | undefined
  isOwner: boolean
  queue: QueueItem[]
  agents: ActiveAgent[]
  kilder: CoworkKilder
  onResolveQueue: (id: string, decision: 'approve' | 'reject') => void
  extras: CoworkExtras
}) {
  const [detalje, setDetalje] = useState<Tab | null>(null)
  if (detalje) {
    return (
      <>
        <button type="button" className="arbejde-tilbage" onClick={() => setDetalje(null)}>
          <ArrowLeft size={14} /> Overblik
        </button>
        <MissionControl config={props.config} isOwner={props.isOwner} queue={props.queue}
          onResolveQueue={props.onResolveQueue} extras={props.extras} startTab={detalje} />
      </>
    )
  }
  return (
    <MissionControlForside {...props} onDetalje={setDetalje}
      onResolveShare={props.extras.onResolveShare} shareGuard={props.extras.shareGuard}
      onSeLeverancer={() => emitZone('workspace')} />
  )
}
