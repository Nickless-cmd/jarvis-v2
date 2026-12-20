export interface NativeBoxLayout { columns: number; spans?: number[] }
/** Undefined preserves legacy layout; null rejects an explicitly malformed layout. */
export function parseBoxLayout(raw: Record<string, unknown>): NativeBoxLayout | null | undefined {
  if (!Object.hasOwn(raw, 'layout')) return undefined
  const x = raw.layout
  if (!x || typeof x !== 'object' || Array.isArray(x)) return null
  const layout = x as Record<string, unknown>
  if (Object.keys(layout).some(k => k !== 'columns' && k !== 'spans')) return null
  const columns = layout.columns
  if (typeof columns !== 'number' || !Number.isInteger(columns) || columns < 1 || columns > 3 || raw.retning !== 'grid') return null
  if (!Array.isArray(raw.children) || raw.children.length < 1 || raw.children.length > 8) return null
  if (Object.hasOwn(layout, 'spans')) {
    const spans = layout.spans
    if (!Array.isArray(spans) || spans.length !== raw.children.length || spans.some(v => typeof v !== 'number' || !Number.isInteger(v) || v < 1 || v > columns)) return null
    return { columns, spans }
  }
  return { columns }
}
