import { JarvisRing } from './JarvisRing'

/** Keep the state accessible. Motion belongs to the session and active round. */
export function PresenceDot({ status }: { status: string }) {
  const tone = status === 'working' ? 'working' : status === 'error' || status === 'interrupted' ? 'error' : 'idle'
  const label = tone === 'working' ? 'Jarvis arbejder…' : tone === 'error' ? 'Afbrudt' : 'Jarvis'
  return (
    <span className="puls-presence" title={label} aria-label={label}>
      <JarvisRing size={22} tone={tone} />
    </span>
  )
}
