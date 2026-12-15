import type { ContentBlock } from '../../lib/sseProtocol'

/** Only internally marked, server-projected cards reach this component. */
export function RegisteredPresentations({ blocks }: { blocks: ContentBlock[] }) {
  return <>{blocks.map((block) => block.type === 'tool_use' && block.registeredPresentation ? (
    <section key={block.id} className="chat-flow-registered-card" aria-label={block.name === 'list_my_routines' ? 'Rutiner' : 'Sideopgaver'}>
      <strong>{block.name === 'list_my_routines' ? 'Rutiner' : 'Sideopgaver'}</strong>
      <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{block.result}</p>
    </section>
  ) : null)}</>
}
