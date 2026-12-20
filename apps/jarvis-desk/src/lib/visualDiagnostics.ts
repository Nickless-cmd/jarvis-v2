import type { RenderAckCoordinator } from './renderAck'

export type VisualIssue = 'missing_mount' | 'invalid_data' | 'clipping' | 'control_failure'
export interface VisualEvidence {
  /** Only true after a completed render is independently known to require a mount. */
  mountExpected?: boolean
  data?: 'valid' | 'invalid' | 'unknown'
  /** Explicit widget evidence; geometry cannot prove a control works. */
  control?: 'passed' | 'failed' | 'unknown'
}
export interface VisualDiagnostics {
  outcome: 'rendered' | 'render_failed' | 'unknown'
  mount: 'connected' | 'missing' | 'unknown'
  paint: 'unknown'
  control: 'passed' | 'failed' | 'unknown'
  width: number | null
  height: number | null
  issues: VisualIssue[]
  inspected: number
  truncated: boolean
}
const MAX_ELEMENTS = 256
const clipped = (overflow: string, client: number, scroll: number) =>
  (overflow === 'hidden' || overflow === 'clip') && client > 0 && scroll > client + 1
const hidden = (element: HTMLElement, style: CSSStyleDeclaration) =>
  element.hidden || style.display === 'none' || style.visibility === 'hidden' || style.visibility === 'collapse'
const dimension = (value: number): number | null => Number.isFinite(value) && value > 0
  ? Math.min(100000, Math.round(value)) : null

/** Geometry-only snapshot. No text, attributes containing payloads, network, logs or actions.
 * Paint/interaction success is deliberately not inferred from a DOM mount.
 * Call before consuming the existing ACK offer; a later snapshot cannot reopen it.
 */
export function inspectVisualSurface(root: HTMLElement | null, evidence: VisualEvidence = {}): VisualDiagnostics {
  const result: VisualDiagnostics = {
    outcome: 'unknown', mount: 'unknown', paint: 'unknown', control: evidence.control ?? 'unknown',
    width: null, height: null, issues: [], inspected: 0, truncated: false,
  }
  if (evidence.data === 'invalid') result.issues.push('invalid_data')
  if (evidence.control === 'failed') result.issues.push('control_failure')
  const finish = () => {
    if (result.issues.length) result.outcome = 'render_failed'
    return result
  }
  if (!root?.isConnected) {
    if (evidence.mountExpected) { result.mount = 'missing'; result.issues.push('missing_mount') }
    return finish()
  }
  result.mount = 'connected'
  const view = root.ownerDocument.defaultView
  if (!view) return finish()
  try {
    // Hidden ancestors (e.g. inactive tabs) are intentionally unobserved, not broken.
    let ancestor: HTMLElement | null = root
    let depth = 0
    while (ancestor && depth++ < MAX_ELEMENTS) {
      if (hidden(ancestor, view.getComputedStyle(ancestor))) return finish()
      ancestor = ancestor.parentElement
    }
    if (ancestor) { result.truncated = true; return finish() }
    const rect = root.getBoundingClientRect()
    result.width = dimension(rect.width); result.height = dimension(rect.height)
    if (result.width === null || result.height === null) return finish()
    // TreeWalker avoids materializing an arbitrarily large querySelectorAll result.
    const walker = root.ownerDocument.createTreeWalker(root, 1)
    let element: Element | null = root
    while (element && result.inspected < MAX_ELEMENTS) {
      result.inspected++
      const style = view.getComputedStyle(element)
      if (hidden(element as HTMLElement, style)) {
        // Skip hidden subtrees without traversing or inspecting their descendants.
        let next: Node | null = walker.nextSibling()
        while (!next && walker.parentNode() && walker.currentNode !== root) next = walker.nextSibling()
        element = next as Element | null
        continue
      }
      const intentionalMapViewport = element.getAttribute('data-visual-viewport') === 'map'
      if (!intentionalMapViewport && (clipped(style.overflowX || style.overflow, element.clientWidth, element.scrollWidth)
        || clipped(style.overflowY || style.overflow, element.clientHeight, element.scrollHeight))) {
        if (!result.issues.includes('clipping')) result.issues.push('clipping')
      }
      element = walker.nextNode() as Element | null
    }
    result.truncated = element !== null
    if (!result.truncated) result.outcome = 'rendered'
  } catch { result.outcome = 'unknown' }
  return finish()
}

/** Existing coordinator owns run/surface/revision/nonce authority and one-shot consumption. */
export function reportVisualDiagnostics(
  ack: Pick<RenderAckCoordinator, 'mounted' | 'failed'>,
  source: { blockIndex: number; start: number; end: number; turn: string },
  diagnostics: VisualDiagnostics,
): void {
  const { blockIndex, start, end, turn } = source
  if (diagnostics.outcome === 'render_failed') ack.failed(blockIndex, start, end, turn)
  else if (diagnostics.outcome === 'rendered') ack.mounted(blockIndex, start, end, turn)
}
