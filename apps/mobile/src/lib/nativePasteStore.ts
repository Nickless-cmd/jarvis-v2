/** Native paste lifecycle. The adapter commits an encrypted snapshot atomically. */
export interface NativePaste { id: string; text: string; lines: number; created: number; reference?: string; serverId?: string }
interface Snapshot { version: 1; scope: string; records: Record<string, NativePaste>; drafts: Record<string, string[]>; deliveries?: Record<string, boolean>; draftTexts?: Record<string, string> }
export interface PasteDisk {
  read(): Promise<string | null>
  write(value: string): Promise<void>
  clear(): Promise<void>
  hash(value: string): Promise<string>
}
const MAX_CHARS = 5_000_000
const MAX_AGE = 30 * 86400_000
export const nativePasteLines = (text: string) => text ? (text.endsWith('\n') ? text.slice(0, -1) : text).split('\n').length : 0
export const largePaste = (text: string) => text.length > 2000 || nativePasteLines(text) > 20
export const parseNativePaste = (value: string) => /^\[paste:([A-Za-z0-9_-]+) \+(\d+) linjer\]$/.exec(value)
export const localPasteMarker = (id: string) => `[Indsat ${id.slice(0, 12)}]`
const MARKER = /\[Indsat ([a-f0-9]{12})\]/g
export const hasNativeMarker = (text: string) => /\[Indsat [a-f0-9]{1,12}/.test(text)
const localIds = (text: string, records: Record<string, NativePaste>) => Array.from(text.matchAll(MARKER), m => {
  const matches = Object.keys(records).filter(id => id.startsWith(m[1]!))
  if (matches.length !== 1) throw new Error('Ukendt eller tvetydig paste-markør')
  return matches[0]!
})
export class NativePasteStore {
  private tail: Promise<unknown> = Promise.resolve()
  private state?: Snapshot
  private closed = false
  constructor(readonly scope: string, private disk: PasteDisk, private now = Date.now) {
    if (!scope) throw new Error('Paste-lager mangler konto')
  }
  private serial<T>(work: () => Promise<T>): Promise<T> {
    const result = this.tail.then(async () => { if (this.closed) throw new Error('Paste-lager er lukket'); return work() })
    this.tail = result.catch(() => undefined)
    return result
  }
  private async load(): Promise<Snapshot> {
    if (this.state) return this.state
    const raw = await this.disk.read()
    const data: Snapshot = raw ? JSON.parse(raw) : { version: 1, scope: this.scope, records: {}, drafts: {} }
    if (data.version !== 1 || data.scope !== this.scope || !data.records || !data.drafts) throw new Error('Paste-lager kan ikke læses sikkert')
    this.state = data
    return data
  }
  private async commit(next: Snapshot) {
    if (this.closed) throw new Error('Paste-lager er lukket')
    const pinned = new Set(Object.values(next.drafts).flat())
    for (const [id, row] of Object.entries(next.records)) if (!pinned.has(id) && this.now() - row.created > MAX_AGE) delete next.records[id]
    if (Object.values(next.records).reduce((sum, r) => sum + r.text.length, 0) + Object.values(next.draftTexts ?? {}).reduce((sum, t) => sum + t.length, 0) > MAX_CHARS) throw new Error('Paste-lager er fuldt. Fjern en kladde før du prøver igen.')
    await this.disk.write(JSON.stringify(next))
    if (this.closed) throw new Error('Paste-lager er lukket')
    this.state = next
  }
  // The first upload allocates a real session before the first send. Move
  // both the draft and its paste references in one encrypted disk commit.
  moveDraft(from: string, to: string) { return this.serial(async () => {
    const s = await this.load()
    if (from === to || (!s.draftTexts?.[from] && !s.drafts[from]?.length)) return
    if (s.deliveries?.[from] || s.deliveries?.[to] || s.draftTexts?.[to] || s.drafts[to]?.length)
      throw new Error('Kladden kan ikke flyttes sikkert')
    const drafts = { ...s.drafts, [to]: s.drafts[from] ?? [] }
    const draftTexts = { ...s.draftTexts, [to]: s.draftTexts?.[from] ?? '' }
    delete drafts[from]
    delete draftTexts[from]
    await this.commit({ ...s, records: { ...s.records }, drafts, draftTexts })
  }) }
  draft(key: string) { return this.serial(async () => { const s = await this.load(); return (s.drafts[key] ?? []).map(id => { const row = s.records[id]; if (!row) throw new Error('Kladdens paste mangler'); return { ...row } }) }) }
  text(key: string) { return this.serial(async () => (await this.load()).draftTexts?.[key] ?? '') }
  edit(key: string, text: string) { return this.serial(async () => {
    const s = await this.load(), ids = localIds(text, s.records)
    if (ids.some(id => !s.records[id])) throw new Error('Ukendt lokal paste-reference')
    await this.commit({ ...s, records: { ...s.records }, drafts: { ...s.drafts, [key]: ids }, draftTexts: { ...s.draftTexts, [key]: text } })
  }) }
  add(key: string, text: string, insertion?: { prefix: string; suffix: string }) {
    return this.serial(async () => {
      if (text.length > MAX_CHARS) throw new Error('Den indsatte tekst er for stor til det lokale lager')
      const s = await this.load(), id = await this.disk.hash(text)
      const row = s.records[id] ?? { id, text, lines: nativePasteLines(text), created: this.now() }
      const document = insertion ? insertion.prefix + localPasteMarker(id) + insertion.suffix : ((s.draftTexts?.[key] || '') + localPasteMarker(id))
      const draft = localIds(document, { ...s.records, [id]: row })
      await this.commit({ ...s, records: { ...s.records, [id]: row }, drafts: { ...s.drafts, [key]: draft }, draftTexts: { ...s.draftTexts, [key]: document } })
      return { ...row }
    })
  }
  remove(key: string, index: number) { return this.serial(async () => {
    const s = await this.load(), ids = [...(s.drafts[key] ?? [])]
    let occurrence = -1
    const document = (s.draftTexts?.[key] ?? '').replace(MARKER, marker => ++occurrence === index ? '' : marker)
    ids.splice(index, 1)
    await this.commit({ ...s, records: { ...s.records }, drafts: { ...s.drafts, [key]: ids }, draftTexts: { ...s.draftTexts, [key]: document } })
  }) }
  uncertain(key: string) { return this.serial(async () => !!(await this.load()).deliveries?.[key]) }
  beginDelivery(key: string) { return this.serial(async () => {
    const s = await this.load()
    if (s.deliveries?.[key]) throw new Error('Kontrollér samtalen før et nyt sendeforsøg')
    await this.commit({ ...s, records: { ...s.records }, deliveries: { ...s.deliveries, [key]: true } })
  }) }
  allowRetry(key: string) { return this.serial(async () => {
    const s = await this.load(), deliveries = { ...s.deliveries }; delete deliveries[key]
    await this.commit({ ...s, records: { ...s.records }, deliveries })
  }) }
  acknowledge(key: string, expected: string[]) { return this.serial(async () => {
    const s = await this.load()
    if (JSON.stringify(s.drafts[key] ?? []) !== JSON.stringify(expected)) throw new Error('Kladden blev ændret under afsendelse')
    const drafts = { ...s.drafts }; delete drafts[key]
    const deliveries = { ...s.deliveries }; delete deliveries[key]
    const draftTexts = { ...s.draftTexts }; delete draftTexts[key]
    await this.commit({ ...s, records: { ...s.records }, drafts, deliveries, draftTexts })
  }) }
  sync(key: string, post: (text: string) => Promise<{ paste_id: string; reference: string }>) {
    return this.serial(async () => {
      let s = await this.load()
      if (s.deliveries?.[key]) throw new Error('Kontrollér samtalen før et nyt sendeforsøg')
      const ids = [...(s.drafts[key] ?? [])], refs: string[] = []
      for (const id of ids) {
        let row = s.records[id]
        if (!row) throw new Error('Indsat tekst mangler i lageret')
        if (!row.reference) {
          const result = await post(row.text), parsed = parseNativePaste(result.reference)
          if (!parsed || parsed[1] !== result.paste_id || Number(parsed[2]) !== row.lines) throw new Error('Serverens paste-kvittering er ugyldig')
          row = { ...row, reference: result.reference, serverId: result.paste_id }
          s = { ...s, records: { ...s.records, [id]: row }, drafts: { ...s.drafts } }
          await this.commit(s)
        }
        refs.push(row.reference!)
      }
      let index = 0
      const message = (s.draftTexts?.[key] ?? '').replace(MARKER, () => refs[index++]!)
      if (hasNativeMarker(message)) throw new Error('En lokal paste-markør er ændret. Fjern den eller gendan kladden før send.')
      return { ids, references: refs, message }
    })
  }
  resolve(serverId: string, get: () => Promise<string>) { return this.serial(async () => {
    const s = await this.load(), hit = Object.values(s.records).find(row => row.serverId === serverId)
    if (hit) return hit.text
    const text = await get(), id = await this.disk.hash(text)
    const row: NativePaste = { id, text, lines: nativePasteLines(text), created: this.now(), serverId, reference: `[paste:${serverId} +${nativePasteLines(text)} linjer]` }
    await this.commit({ ...s, records: { ...s.records, [id]: row }, drafts: { ...s.drafts } })
    return text
  }) }
  async closeAndPurge() {
    this.closed = true
    await this.tail
    this.state = undefined
    await this.disk.clear()
  }
}
