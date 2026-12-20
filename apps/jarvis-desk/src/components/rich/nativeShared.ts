/** Bounded numeric adapter for one box. No storage, transport or actions. */
import { vurderUdtryk } from '../../lib/udtryk'
type Obj = Record<string, any>
export type SharedBinding = { bind: string; owner: number; min: number; max: number; value: number }
export type SharedProjection = { child: number; path: (string | number)[]; expr: string; bounds?: [number,number] }
export type NativeShared = { bindings: SharedBinding[]; derived: { bind: string; expr: string }[]; projections: SharedProjection[] }
const name = (v: unknown): v is string => typeof v === 'string' && /^[a-zA-Z][a-zA-Z0-9_]{0,39}$/.test(v) && !['state','constructor','prototype','__proto__','round','pow'].includes(v)
const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && Math.abs(v) <= 1e9
function expression(expr: unknown, known: Set<string>): expr is string {
  if (typeof expr !== 'string' || !expr.length || expr.length > 200 || !/^[a-zA-Z0-9_+*/%().,\s-]+$/.test(expr)) return false
  // Deliberately narrow arithmetic subset of the existing evaluator.
  if (/\.[a-zA-Z_]/.test(expr)) return false
  return (expr.match(/[a-zA-Z_][a-zA-Z0-9_]*/g) || []).every(id => known.has(id))
}
function number(expr: string, values: Record<string, number>): number | null {
  const result = vurderUdtryk(expr, values)
  return !result.advarsler.length && finite(result.vaerdi) ? result.vaerdi : null
}
function target(child: Obj | undefined, path: unknown): path is (string | number)[] {
  if (!Array.isArray(path)) return false
  const idx = (v: unknown) => Number.isInteger(v) && Number(v) >= 0 && Number(v) < 40
  const permitted = child?.type === 'stats' && path.length === 3 && path[0] === 'items' && idx(path[1]) && path[2] === 'value'
    || child?.type === 'chart' && path.length === 4 && path[0] === 'series' && idx(path[1]) && path[2] === 'values' && idx(path[3])
    || child?.type === 'scene' && path.length === 3 && path[0] === 'elements' && idx(path[1]) && ['x','y','w','h','r','rotation','scale','opacity'].includes(path[2])
  if (!permitted) return false
  let value: unknown = child
  for (const key of path) {
    if (!value || typeof value !== 'object' || !Object.prototype.hasOwnProperty.call(value, key)) return false
    value = (value as Obj)[key]
  }
  return true
}
export function parseShared(raw: unknown, children: readonly Obj[]): NativeShared | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw) || children.some(c => !c || typeof c !== 'object' || Array.isArray(c))) return null
  const r = raw as Obj
  if (Object.keys(r).some(k => !['bindings','derived','projections'].includes(k)) || !Array.isArray(r.bindings) || !r.bindings.length || r.bindings.length > 8 || !Array.isArray(r.derived ?? []) || (r.derived?.length ?? 0) > 16 || !Array.isArray(r.projections) || !r.projections.length || r.projections.length > 40 || children.length > 8) return null
  const known = new Set<string>()
  const bindings: SharedBinding[] = []
  for (const b of r.bindings) {
    if (!b || !name(b.bind) || known.has(b.bind) || !Number.isInteger(b.owner)) return null
    const child = children[b.owner]
    if (!child || !['control','scene'].includes(child.type) || !Array.isArray(child.fields)) return null
    const fields = child.fields.filter((f: Obj) => f?.bind === b.bind && f.kind === 'slider')
    if (fields.length !== 1) return null
    // A name has exactly one control owner inside the composition.
    if (children.reduce((n, c) => n + (Array.isArray(c.fields) ? c.fields.filter((f: Obj) => f?.bind === b.bind).length : 0), 0) !== 1) return null
    const f = fields[0]
    if (![f.min,f.max,f.value].every(finite) || f.min >= f.max || f.value < f.min || f.value > f.max) return null
    bindings.push({bind:b.bind,owner:b.owner,min:f.min,max:f.max,value:f.value}); known.add(b.bind)
  }
  const derived: NativeShared['derived'] = []
  // Topologically ordered declarations make cycles impossible, without recursive work.
  for (const d of r.derived ?? []) {
    if (!d || !name(d.bind) || known.has(d.bind) || !expression(d.expr, known)) return null
    derived.push({bind:d.bind,expr:d.expr}); known.add(d.bind)
  }
  const projections: SharedProjection[] = []; const targets = new Set<string>()
  for (const p of r.projections) {
    if (!p || !Number.isInteger(p.child) || !target(children[p.child], p.path) || !expression(p.expr, known)) return null
    const child = children[p.child]!
    if (child.type === 'chart' && (child.kind === 'pie' || child.yAxis?.domain)) return null
    const field = p.path[p.path.length-1]
    const bounds: [number,number] | undefined = child.type === 'scene' ? field === 'rotation' ? [-360,360] : field === 'scale' ? [.1,4] : field === 'opacity' ? [0,1] : [0,100] : undefined
    const key = JSON.stringify([p.child,p.path]); if (targets.has(key)) return null
    targets.add(key); projections.push({child:p.child,path:[...p.path],expr:p.expr,...(bounds ? {bounds} : {})})
  }
  const spec = {bindings,derived,projections}
  const values = sharedValues(spec, {})
  return Object.keys(values).length === bindings.length + derived.length && projectShared(spec, children, values) ? spec : null
}
export function sharedValues(spec: NativeShared, state: Record<string, unknown>): Record<string, number> {
  const values: Record<string, number> = {}
  for (const b of spec.bindings) {
    const v = state[b.bind]
    values[b.bind] = finite(v) && v >= b.min && v <= b.max ? v : b.value
  }
  for (const d of spec.derived) {
    const v = number(d.expr, values)
    if (v === null) return {} // Failure is checked by projection evaluation, never substitutes zero.
    values[d.bind] = v
  }
  return values
}
export function updateShared(spec: NativeShared, state: Record<string, unknown>, bind: string, value: number): Record<string, number> | null {
  const b = spec.bindings.find(b => b.bind === bind)
  if (!b || !finite(value) || value < b.min || value > b.max) return null
  const next = Object.fromEntries(spec.bindings.map(b => [b.bind, sharedValues(spec,state)[b.bind]!]))
  next[bind] = value
  const values = sharedValues(spec,next)
  return Object.keys(values).length && spec.projections.every(p => {const v=number(p.expr,values);return v!==null && (!p.bounds || v>=p.bounds[0] && v<=p.bounds[1])}) ? next : null
}
export function projectShared<T extends Obj>(spec: NativeShared, children: readonly T[], values: Record<string, number>): T[] | null {
  const result = structuredClone(children) as T[]
  for (const p of spec.projections) {
    const v = number(p.expr,values); if (v === null || p.bounds && (v < p.bounds[0] || v > p.bounds[1])) return null
    let node: Obj = result[p.child]!
    for (const key of p.path.slice(0,-1)) node = node[key]
    node[p.path[p.path.length-1]!] = result[p.child]!.type === 'chart' ? v : String(v)
  }
  for (const b of spec.bindings) {
    const field = result[b.owner]!.fields.find((f: Obj) => f?.bind === b.bind)
    field.value = values[b.bind]
  }
  return result
}
