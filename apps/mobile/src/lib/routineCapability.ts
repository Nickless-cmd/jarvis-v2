import * as SecureStore from 'expo-secure-store'

// A server which has ever supplied scoped routine output must not silently
// downgrade after an app restart or account switch. This is a pin to the
// configured origin, not a proof of first-contact version or server identity.
const KEY = 'jarvis-routine-scoped-capability-v1'
let queue: Promise<void> = Promise.resolve()

function origin(baseUrl: string): string {
  const url = new URL(baseUrl)
  if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) throw new Error('Invalid server address')
  return url.origin
}

async function read(): Promise<string[]> {
  const raw = await SecureStore.getItemAsync(KEY)
  if (raw === null) return []
  const parsed: unknown = JSON.parse(raw)
  if (!Array.isArray(parsed) || parsed.length > 256 || !parsed.every((item) => typeof item === 'string')) {
    throw new Error('Invalid routine capability state')
  }
  return parsed
}

function serial<T>(work: () => Promise<T>): Promise<T> {
  const result = queue.then(work)
  queue = result.then(() => undefined, () => undefined)
  return result
}

export function routineCapabilityObserved(baseUrl: string): Promise<boolean> {
  return serial(async () => (await read()).includes(origin(baseUrl)))
}

export function markRoutineCapability(baseUrl: string): Promise<void> {
  return serial(async () => {
    const existing = await read()
    const value = origin(baseUrl)
    if (existing.includes(value)) return
    if (existing.length >= 256) throw new Error('Routine capability capacity reached')
    await SecureStore.setItemAsync(KEY, JSON.stringify([...existing, value]))
  })
}
