import type { ContentBlock } from '../../lib/sseProtocol'

/** Only internally marked, server-projected cards reach this component.
 *  Titlen kommer fra registret via serveren — her kendes ingen værktøjsnavne. */
export function RegisteredPresentations({ blocks }: { blocks: ContentBlock[] }) {
  return <>{blocks.map((block) => block.type === 'tool_use' && block.registeredPresentation && block.presentationLabel ? (
    <section key={block.id} className="chat-flow-registered-card" aria-label={block.presentationLabel}>
      <strong>{block.presentationLabel}</strong>
      <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{block.result}</p>
    </section>
  ) : null)}</>
}
